"""Registry that stores tool definitions as files and serves them over MCP."""

import inspect
import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, NotRequired, TypedDict
from urllib.parse import quote

import httpx2
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.tools import Tool
from mcp.types import ToolAnnotations
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError, with_config

from pi_mcp_server.constants import MAX_ERROR_BODY_LENGTH, TOOL_FILE_SUFFIX
from pi_mcp_server.models import (
    URL_PLACEHOLDER_PATTERN,
    ToolFileError,
    ToolMethod,
    ToolParam,
    ToolParamType,
    ToolSpec,
)
from pi_mcp_server.upstream_headers import UpstreamHeaders
from pi_mcp_server.url_allowlist import UrlAllowlist

logger = logging.getLogger(__name__)


class ToolNotFoundError(Exception):
    """The tool does not exist."""


class ToolExistsError(Exception):
    """A tool with the same name already exists."""


class ToolInvalidError(Exception):
    """The tool definition or its arguments are not valid."""


class ToolCallError(Exception):
    """The tool's endpoint could not be called or returned an error."""


class ToolsDirectoryError(Exception):
    """The tools directory can't be used."""


class ToolRegistry:
    """Stores one JSON file per tool and keeps the MCP server's tools in step with them."""

    def __init__(
        self,
        mcp: MCPServer,
        directory: Path,
        allowlist: UrlAllowlist,
        headers: UpstreamHeaders,
        timeout_seconds: float,
    ) -> None:
        """Initialize the ToolRegistry.

        :param MCPServer mcp: The MCP server to register tools with
        :param Path directory: Directory containing the tool files
        :param UrlAllowlist allowlist: URLs that tools can call
        :param UpstreamHeaders headers: Headers to send to tools' endpoints
        :param float timeout_seconds: How long to wait for a tool's endpoint
        """
        self._mcp = mcp
        self._directory = directory
        self._allowlist = allowlist
        self._headers = headers
        self._timeout_seconds = timeout_seconds
        self._tools: dict[str, ToolSpec] = {}
        self.errors: list[ToolFileError] = []

    @property
    def tools(self) -> list[ToolSpec]:
        """All loaded tools, sorted by name."""
        return sorted(self._tools.values(), key=lambda spec: spec.name)

    def get(self, name: str) -> ToolSpec:
        """Get a tool by name.

        :raise ToolNotFoundError: If the tool does not exist
        """
        if name not in self._tools:
            msg = f"Tool '{name}' does not exist"
            raise ToolNotFoundError(msg)
        return self._tools[name]

    def load(self) -> None:
        """Replace the loaded tools with the files on disk, skipping any file that isn't valid.

        :raise ToolsDirectoryError: If the directory was deleted while mounted in a container
        """
        self._directory.mkdir(parents=True, exist_ok=True)
        if self._directory.stat().st_nlink == 0:
            # A bind mount stays attached to a deleted directory, even if a new one is created at the same path
            msg = "The tools directory was deleted or replaced on the host. Restart the container to use the new one."
            raise ToolsDirectoryError(msg)

        for name in list(self._tools):
            self._unregister(name)
        self.errors = []

        for path in sorted(self._directory.glob(f"*{TOOL_FILE_SUFFIX}")):
            try:
                spec = self._read(path)
            except (OSError, ValueError) as e:
                error = _format_validation_error(e) if isinstance(e, ValidationError) else str(e)
                logger.error("Skipping tool file %s: %s", path.name, error)  # noqa: TRY400
                self.errors.append(ToolFileError(file=path.name, error=error))
            else:
                self._register(spec)

        logger.info("Loaded %d tools from %s (%d skipped)", len(self._tools), self._directory, len(self.errors))

    def create(self, spec: ToolSpec) -> None:
        """Add a new tool.

        :raise ToolExistsError: If the name is taken
        :raise ToolInvalidError: If the URL is not allowed
        """
        self._check_name_is_free(spec.name)
        self._check_url(spec)
        self._save(spec)
        self._register(spec)
        logger.info("Created tool: %s", spec.name)

    def replace(self, name: str, spec: ToolSpec) -> None:
        """Replace a tool, renaming it if the new definition has a different name.

        :raise ToolNotFoundError: If the tool does not exist
        :raise ToolExistsError: If the new name is taken
        :raise ToolInvalidError: If the URL is not allowed
        """
        self.get(name)
        if spec.name != name:
            self._check_name_is_free(spec.name)
        self._check_url(spec)
        self._save(spec)
        if spec.name != name:
            self._path(name).unlink(missing_ok=True)
        self._unregister(name)
        self._register(spec)
        logger.info("Replaced tool: %s", name if spec.name == name else f"{name} -> {spec.name}")

    def delete(self, name: str) -> ToolSpec:
        """Delete a tool.

        :return ToolSpec: The deleted tool
        :raise ToolNotFoundError: If the tool does not exist
        """
        spec = self.get(name)
        self._path(name).unlink(missing_ok=True)
        self._unregister(name)
        logger.info("Deleted tool: %s", name)
        return spec

    async def call(self, name: str, arguments: dict[str, Any]) -> str:
        """Call a tool's endpoint.

        :param str name: The name of the tool
        :param dict[str, Any] arguments: Arguments for the tool
        :return str: The body of the response
        :raise ToolNotFoundError: If the tool does not exist
        :raise ToolInvalidError: If the arguments are not valid
        :raise ToolCallError: If the endpoint can't be reached or returns anything other than a success
        """
        spec = self.get(name)
        values = _validate_arguments(spec.params, arguments)
        url = self._build_url(spec, values)
        values = {name: value for name, value in values.items() if name not in spec.path_param_names}
        is_get = spec.method is ToolMethod.GET

        try:
            async with httpx2.AsyncClient(timeout=self._timeout_seconds, follow_redirects=False) as client:
                response = await client.request(
                    spec.method.value,
                    url,
                    headers=self._headers.for_url(url),
                    params=values if is_get else None,
                    json=None if is_get else values,
                )
        except httpx2.TimeoutException as e:
            msg = f"{url} did not respond within {self._timeout_seconds:g} seconds"
            raise ToolCallError(msg) from e
        except httpx2.HTTPError as e:
            msg = f"Could not call {url}: {e or type(e).__name__}"
            raise ToolCallError(msg) from e

        if not response.is_success:
            # Redirects aren't followed, because they could lead outside the allowed base URLs
            detail = response.headers.get("location") if response.is_redirect else response.text[:MAX_ERROR_BODY_LENGTH]
            msg = f"{url} returned HTTP {response.status_code}: {detail}"
            raise ToolCallError(msg)
        return response.text

    def _path(self, name: str) -> Path:
        """Get the path of a tool's file."""
        return self._directory / f"{name}{TOOL_FILE_SUFFIX}"

    def _check_name_is_free(self, name: str) -> None:
        """Check that a name isn't used by a loaded tool or by a file that was skipped."""
        if name in self._tools or self._path(name).exists():
            msg = f"Tool '{name}' already exists"
            raise ToolExistsError(msg)

    def _check_url(self, spec: ToolSpec) -> None:
        """Check that a tool's URL is allowed."""
        try:
            self._allowlist.check(spec.url)
        except ValueError as e:
            raise ToolInvalidError(str(e)) from e

    def _build_url(self, spec: ToolSpec, values: dict[str, Any]) -> str:
        """Put arguments into a tool's URL, and check that the result is still allowed.

        :param ToolSpec spec: The tool
        :param dict[str, Any] values: Valid arguments for the tool
        :return str: The URL to call
        :raise ToolInvalidError: If an argument would change which endpoint is called
        """
        if not spec.path_param_names:
            return spec.url

        url = URL_PLACEHOLDER_PATTERN.sub(lambda match: _escape_path_value(match[1], values[match[1]]), spec.url)
        # The HTTP client removes these segments when it parses the URL, so this can't be left to the allowlist
        if {".", ".."} & set(url.split("/")):
            msg = "Arguments can't make a part of the URL '.' or '..'"
            raise ToolInvalidError(msg)
        try:
            self._allowlist.check(url)
        except ValueError as e:
            raise ToolInvalidError(str(e)) from e
        return url

    def _read(self, path: Path) -> ToolSpec:
        """Read and check a tool's file."""
        spec = ToolSpec.model_validate_json(path.read_text(encoding="utf-8"))
        if spec.name != path.stem:
            msg = f"The file name must match the tool name: {spec.name}{TOOL_FILE_SUFFIX}"
            raise ValueError(msg)
        self._allowlist.check(spec.url)
        return spec

    def _save(self, spec: ToolSpec) -> None:
        """Write a tool's file, swapping it in so that an interrupted write can't leave a broken file."""
        path = self._path(spec.name)
        temporary_path = path.with_suffix(".tmp")
        temporary_path.write_text(json.dumps(spec.model_dump(mode="json"), indent=2) + "\n", encoding="utf-8")
        temporary_path.replace(path)

    def _register(self, spec: ToolSpec) -> None:
        """Add a tool to the registry and, if it's enabled, to the MCP server."""
        if spec.enabled:
            # MCPServer.add_tool only passes this on, but doesn't return the tool, which needs changing
            tool = self._mcp._tool_manager.add_tool(
                self._build_handler(spec),
                name=spec.name,
                description=spec.description,
                annotations=ToolAnnotations(read_only_hint=spec.read_only),
                structured_output=False,
            )
            _forbid_unknown_arguments(tool)
        self._tools[spec.name] = spec

    def _unregister(self, name: str) -> None:
        """Remove a tool from the registry and the MCP server."""
        if self._tools.pop(name).enabled:
            self._mcp.remove_tool(name)

    def _build_handler(self, spec: ToolSpec) -> Callable[..., Any]:
        """Build the function that the MCP server calls, with a signature that describes the tool's parameters."""

        async def handler(**arguments: Any) -> str:  # noqa: ANN401
            try:
                return await self.call(spec.name, arguments)
            except (ToolNotFoundError, ToolInvalidError, ToolCallError) as e:
                raise ToolError(str(e)) from e

        parameters = []
        for param in spec.params:
            param_type = _build_type(param)
            annotation: Any = param_type if param.required else param_type | None
            parameters.append(
                inspect.Parameter(
                    param.name,
                    inspect.Parameter.KEYWORD_ONLY,
                    default=inspect.Parameter.empty if param.required else None,
                    annotation=Annotated[annotation, Field(description=param.description)],
                )
            )
        handler.__name__ = spec.name
        handler.__signature__ = inspect.Signature(parameters, return_annotation=str)  # ty:ignore[missing-attribute]
        return handler


def _build_type(param: ToolParam) -> Any:  # noqa: ANN401
    """Get the type that describes a parameter to MCP clients.

    Objects become a TypedDict, because its fields can have names that a Pydantic model already uses.
    """
    if param.type is not ToolParamType.OBJECT:
        return param.type.python_type

    fields: dict[str, Any] = {}
    for field in param.params:
        field_type: Any = _build_type(field)
        if field.required:
            fields[field.name] = Annotated[field_type, Field(description=field.description)]
        else:
            fields[field.name] = NotRequired[Annotated[field_type | None, Field(description=field.description)]]
    return with_config(ConfigDict(extra="forbid"))(TypedDict(param.name, fields))  # ty:ignore[invalid-argument-type]


def _validate_arguments(params: list[ToolParam], arguments: dict[str, Any], parent: str = "") -> dict[str, Any]:
    """Check arguments against parameters, leaving out optional ones that weren't given.

    :param list[ToolParam] params: Parameters of a tool, or fields of an object
    :param dict[str, Any] arguments: Arguments for them
    :param str parent: Where the object is, such as "note.", for error messages
    :return dict[str, Any]: The arguments, converted to the parameters' types
    :raise ToolInvalidError: If the arguments are not valid
    """
    unknown = sorted(set(arguments) - {param.name for param in params})
    if unknown:
        msg = f"Unknown arguments: {', '.join(f'{parent}{name}' for name in unknown)}"
        raise ToolInvalidError(msg)

    values = {}
    for param in params:
        name = f"{parent}{param.name}"
        value = arguments.get(param.name)
        if value is None:
            if param.required:
                msg = f"Missing argument: {name}"
                raise ToolInvalidError(msg)
            continue
        try:
            value = TypeAdapter(param.type.python_type).validate_python(value)
        except ValidationError as e:
            msg = f"Argument '{name}' must be of type {param.type.value}"
            raise ToolInvalidError(msg) from e
        if param.type is ToolParamType.OBJECT:
            value = _validate_arguments(param.params, value, f"{name}.")
        values[param.name] = value
    return values


def _escape_path_value(name: str, value: Any) -> str:  # noqa: ANN401
    """Escape an argument so that it stays within its part of a URL's path.

    :param str name: The name of the parameter
    :param Any value: The argument
    :return str: The escaped text
    :raise ToolInvalidError: If the argument is empty or contains a slash
    """
    text = str(value).lower() if isinstance(value, bool) else str(value)
    # Many servers decode an escaped slash before choosing the endpoint, so escaping isn't enough
    if not text or "/" in text or "\\" in text:
        msg = f"Argument '{name}' is part of the URL, so it can't be empty or contain slashes"
        raise ToolInvalidError(msg)
    return quote(text, safe="")


def _forbid_unknown_arguments(tool: Tool) -> None:
    """Make the MCP server refuse arguments that a tool doesn't have, and say so in the tool's schema.

    The MCP library drops them before calling the handler, so a misspelt argument would be ignored without an error.

    :param Tool tool: The tool, as the MCP server holds it
    """
    arg_model = tool.fn_metadata.arg_model
    tool.fn_metadata.arg_model = type(arg_model.__name__, (arg_model,), {"model_config": ConfigDict(extra="forbid")})
    tool.parameters["additionalProperties"] = False


def _format_validation_error(error: ValidationError) -> str:
    """Summarize a validation error on one line."""
    return "; ".join(
        f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}" if item["loc"] else item["msg"]
        for item in error.errors()
    )
