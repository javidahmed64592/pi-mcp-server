"""Pydantic models for the server."""

import re
from enum import StrEnum
from keyword import iskeyword
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from python_template_server.models import BaseResponse, TemplateServerConfig

URL_PLACEHOLDER_PATTERN = re.compile(r"\{([^{}]*)\}")


# Server configuration
class ToolsConfig(BaseModel):
    """Configuration for calling tools."""

    timeout_seconds: float = Field(default=10.0, gt=0, le=300, description="How long to wait for a tool's endpoint")


class PiMcpServerConfig(TemplateServerConfig):
    """Configuration model for the MCP server."""

    tools: ToolsConfig = Field(default_factory=ToolsConfig, description="Tool configuration")


# Tool definitions
class ToolMethod(StrEnum):
    """HTTP methods a tool can use."""

    GET = "GET"
    POST = "POST"


class ToolParamType(StrEnum):
    """Types a tool parameter can have."""

    STRING = "string"
    INTEGER = "integer"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"

    @property
    def python_type(self) -> type:
        """Get the Python type for this parameter type."""
        return {"string": str, "integer": int, "number": float, "boolean": bool, "object": dict}[self.value]


def _check_unique_names(params: list["ToolParam"]) -> list["ToolParam"]:
    """Reject repeated parameter names."""
    names = [param.name for param in params]
    if len(names) != len(set(names)):
        msg = "Parameter names must be unique"
        raise ValueError(msg)
    return params


class ToolParam(BaseModel):
    """A single input to a tool, or a field of one that is an object."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        ..., pattern=r"^[a-zA-Z][a-zA-Z0-9_]*$", max_length=64, description="Name sent to the tool's endpoint"
    )
    type: ToolParamType = Field(..., description="Type of the parameter")
    description: str = Field(..., min_length=1, description="What the parameter means, written for the model")
    required: bool = Field(default=True, description="Whether the parameter must be given")
    params: list["ToolParam"] = Field(
        default_factory=list,
        exclude_if=lambda params: not params,
        description="Fields of an object. Other types don't have any.",
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, name: str) -> str:
        """Reject names that can't be used in the generated function signature."""
        if iskeyword(name):
            msg = f"'{name}' is a reserved word"
            raise ValueError(msg)
        return name

    @field_validator("params")
    @classmethod
    def validate_unique_params(cls, params: list["ToolParam"]) -> list["ToolParam"]:
        """Reject repeated field names."""
        return _check_unique_names(params)

    @model_validator(mode="after")
    def validate_object(self) -> Self:
        """Check that objects have fields, and that nothing else does."""
        if self.type is ToolParamType.OBJECT and not self.params:
            msg = "An object needs at least one field"
            raise ValueError(msg)
        if self.type is not ToolParamType.OBJECT and self.params:
            msg = "Only an object can have fields"
            raise ValueError(msg)
        return self


class ToolSpec(BaseModel):
    """Definition of a tool that calls an HTTP endpoint."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., pattern=r"^[a-z][a-z0-9_]*$", max_length=64, description="Unique name of the tool")
    description: str = Field(
        ..., min_length=1, description="What the tool returns and when to use it, written for the model"
    )
    method: ToolMethod = Field(default=ToolMethod.GET, description="HTTP method used to call the endpoint")
    url: str = Field(
        ...,
        description="Endpoint to call, which must be under an allowed base URL. "
        "A name in braces, such as {id}, is replaced with the parameter of that name.",
    )
    params: list[ToolParam] = Field(
        default_factory=list,
        description="Inputs. Those not in the URL are sent as a query string for GET or a JSON body for POST.",
    )
    read_only: bool = Field(default=False, description="Whether the tool only reads data")
    enabled: bool = Field(default=True, description="Whether MCP clients can see the tool")

    @field_validator("params")
    @classmethod
    def validate_unique_params(cls, params: list[ToolParam]) -> list[ToolParam]:
        """Reject repeated parameter names."""
        return _check_unique_names(params)

    @property
    def path_param_names(self) -> set[str]:
        """Names of the parameters that are part of the URL."""
        return set(URL_PLACEHOLDER_PATTERN.findall(self.url))

    @model_validator(mode="after")
    def validate_param_locations(self) -> Self:
        """Check that every parameter can be sent where it belongs: the path, the query string or the body."""
        if any(brace in URL_PLACEHOLDER_PATTERN.sub("", self.url) for brace in "{}"):
            msg = "The URL has a brace without a matching one"
            raise ValueError(msg)

        params = {param.name: param for param in self.params}
        for name in sorted(self.path_param_names):
            if name not in params:
                msg = f"The URL contains {{{name}}}, but there is no parameter with that name"
                raise ValueError(msg)
            if not params[name].required or params[name].type is ToolParamType.OBJECT:
                msg = f"Parameter '{name}' is part of the URL, so it must be required and can't be an object"
                raise ValueError(msg)

        if self.method is ToolMethod.GET and any(param.type is ToolParamType.OBJECT for param in self.params):
            msg = "GET sends parameters as a query string, which can't contain an object. Use POST."
            raise ValueError(msg)
        return self


class ToolFileError(BaseModel):
    """A tool file that could not be loaded."""

    file: str = Field(..., description="Name of the file")
    error: str = Field(..., description="Why the file was skipped")


# API response models
class ToolListResponse(BaseResponse):
    """Response model for listing tools."""

    tools: list[ToolSpec] = Field(..., description="Loaded tool definitions")
    errors: list[ToolFileError] = Field(default_factory=list, description="Tool files that were skipped")


class ToolResponse(BaseResponse):
    """Response model for actions on a single tool."""

    tool: ToolSpec = Field(..., description="The tool definition")


class ToolTestResponse(BaseResponse):
    """Response model for test runs of a tool."""

    result: Any = Field(..., description="What the tool's endpoint returned")
