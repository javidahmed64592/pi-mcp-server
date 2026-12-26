"""Unit tests for the pi_mcp_server.tool_registry module."""

import asyncio
import json
from pathlib import Path

import httpx2
import pytest
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from pi_mcp_server.models import ToolMethod, ToolParam, ToolParamType, ToolSpec
from pi_mcp_server.tool_registry import (
    ToolCallError,
    ToolExistsError,
    ToolInvalidError,
    ToolNotFoundError,
    ToolRegistry,
)
from pi_mcp_server.url_allowlist import UrlAllowlist
from tests.conftest import Upstream


def mcp_tool_names(mcp: MCPServer) -> list[str]:
    """List the names of the tools that MCP clients can see."""
    return [tool.name for tool in asyncio.run(mcp.list_tools())]


class TestStorage:
    """Unit tests for storing tools."""

    def test_create(self, registry: ToolRegistry, mcp: MCPServer, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that a new tool is saved and registered."""
        registry.create(tool_spec)

        assert registry.tools == [tool_spec]
        assert [path.name for path in tools_directory.iterdir()] == ["get_history.json"]
        assert ToolSpec.model_validate_json((tools_directory / "get_history.json").read_text()) == tool_spec
        assert mcp_tool_names(mcp) == ["get_history"]

    def test_create_existing(self, registry: ToolRegistry, tool_spec: ToolSpec) -> None:
        """Test that a name can't be used twice."""
        registry.create(tool_spec)
        with pytest.raises(ToolExistsError):
            registry.create(tool_spec)

    def test_create_does_not_overwrite_skipped_file(
        self, registry: ToolRegistry, tools_directory: Path, tool_spec: ToolSpec
    ) -> None:
        """Test that a file that could not be loaded is kept."""
        path = tools_directory / "get_history.json"
        path.write_text("broken")
        registry.load()
        with pytest.raises(ToolExistsError):
            registry.create(tool_spec)
        assert path.read_text() == "broken"

    def test_create_disallowed_url(self, registry: ToolRegistry, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that a tool can't call a URL that isn't allowed."""
        with pytest.raises(ToolInvalidError):
            registry.create(tool_spec.model_copy(update={"url": "http://elsewhere/"}))
        assert list(tools_directory.iterdir()) == []

    def test_replace(self, registry: ToolRegistry, mcp: MCPServer, tool_spec: ToolSpec) -> None:
        """Test that MCP clients see an edited tool."""
        registry.create(tool_spec)
        registry.replace("get_history", tool_spec.model_copy(update={"description": "Changed.", "params": []}))

        (tool,) = asyncio.run(mcp.list_tools())
        assert tool.description == "Changed."
        assert tool.input_schema["properties"] == {}

    def test_rename(self, registry: ToolRegistry, mcp: MCPServer, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that renaming a tool removes the old one."""
        registry.create(tool_spec)
        registry.replace("get_history", tool_spec.model_copy(update={"name": "renamed"}))

        assert mcp_tool_names(mcp) == ["renamed"]
        assert [path.name for path in tools_directory.iterdir()] == ["renamed.json"]

    def test_rename_to_existing(self, registry: ToolRegistry, tool_spec: ToolSpec) -> None:
        """Test that a tool can't be renamed over another."""
        other = tool_spec.model_copy(update={"name": "other"})
        registry.create(tool_spec)
        registry.create(other)
        with pytest.raises(ToolExistsError):
            registry.replace("get_history", other)
        assert registry.tools == [tool_spec, other]

    def test_disable(self, registry: ToolRegistry, mcp: MCPServer, tool_spec: ToolSpec) -> None:
        """Test that a disabled tool is kept but hidden from MCP clients."""
        registry.create(tool_spec)
        registry.replace("get_history", tool_spec.model_copy(update={"enabled": False}))
        assert len(registry.tools) == 1
        assert mcp_tool_names(mcp) == []

        registry.replace("get_history", tool_spec)
        assert mcp_tool_names(mcp) == ["get_history"]

    def test_delete(self, registry: ToolRegistry, mcp: MCPServer, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that a deleted tool is gone everywhere."""
        registry.create(tool_spec)
        registry.delete("get_history")
        assert registry.tools == []
        assert mcp_tool_names(mcp) == []
        assert list(tools_directory.iterdir()) == []

    def test_missing(self, registry: ToolRegistry, tool_spec: ToolSpec) -> None:
        """Test that a tool that doesn't exist can't be replaced or deleted."""
        with pytest.raises(ToolNotFoundError):
            registry.replace("get_history", tool_spec)
        with pytest.raises(ToolNotFoundError):
            registry.delete("get_history")

    def test_load(self, registry: ToolRegistry, mcp: MCPServer, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that loading follows changes to the files and reports the ones it skips."""
        registry.create(tool_spec)
        added = tool_spec.model_copy(update={"name": "added"})
        disallowed = tool_spec.model_copy(update={"name": "disallowed", "url": "http://elsewhere/"})
        (tools_directory / "get_history.json").unlink()
        (tools_directory / "added.json").write_text(added.model_dump_json())
        (tools_directory / "broken.json").write_text("{")
        (tools_directory / "disallowed.json").write_text(disallowed.model_dump_json())
        (tools_directory / "incomplete.json").write_text(json.dumps({"name": "incomplete"}))
        (tools_directory / "misnamed.json").write_text(added.model_dump_json())
        (tools_directory / "README.md").write_text("Not a tool")

        registry.load()

        assert registry.tools == [added]
        assert mcp_tool_names(mcp) == ["added"]
        errors = {error.file: error.error for error in registry.errors}
        assert set(errors) == {"broken.json", "disallowed.json", "incomplete.json", "misnamed.json"}
        assert "not under an allowed base URL" in errors["disallowed.json"]
        assert "description: Field required" in errors["incomplete.json"]
        assert "added.json" in errors["misnamed.json"]


class TestMcpSchema:
    """Unit tests for how tools are described to MCP clients."""

    def test_schema(self, registry: ToolRegistry, mcp: MCPServer, tool_spec: ToolSpec) -> None:
        """Test the parameters and annotations of a tool."""
        registry.create(tool_spec)

        (tool,) = asyncio.run(mcp.list_tools())
        assert tool.description == "Get recent readings."
        assert tool.annotations is not None
        assert tool.annotations.read_only_hint is True
        assert tool.input_schema["required"] == ["hours"]
        assert tool.input_schema["properties"]["hours"]["type"] == "integer"
        assert tool.input_schema["properties"]["hours"]["description"] == "How far back to look"
        assert tool.input_schema["additionalProperties"] is False

    def test_unknown_arguments(
        self, registry: ToolRegistry, mcp: MCPServer, mock_upstream: Upstream, tool_spec: ToolSpec
    ) -> None:
        """Test that the MCP server refuses arguments that the tool doesn't have, instead of dropping them."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(tool_spec)

        with pytest.raises(ToolError, match="search"):
            asyncio.run(mcp.call_tool("get_history", {"hours": 2, "search": "cpu"}))
        assert requests == []

    def test_nested_schema(self, registry: ToolRegistry, mcp: MCPServer, nested_spec: ToolSpec) -> None:
        """Test that MCP clients see the fields of an object."""
        registry.create(nested_spec)

        (tool,) = asyncio.run(mcp.list_tools())
        note = tool.input_schema["properties"]["note"]
        assert note["description"] == "The note"
        fields = tool.input_schema["$defs"][note["$ref"].removeprefix("#/$defs/")]
        assert fields["required"] == ["title"]
        assert fields["properties"]["title"]["description"] == "Title"
        assert fields["additionalProperties"] is False

    def test_nested_call(
        self, registry: ToolRegistry, mcp: MCPServer, mock_upstream: Upstream, nested_spec: ToolSpec
    ) -> None:
        """Test that the MCP server passes on an object, and refuses fields that it doesn't have."""
        requests = mock_upstream(lambda _: httpx2.Response(200, text="ok"))
        registry.create(nested_spec)

        asyncio.run(mcp.call_tool("change_note", {"action": "create", "note": {"title": "Hi"}}))
        assert json.loads(requests[0].content) == {"action": "create", "note": {"title": "Hi"}}
        with pytest.raises(ToolError, match="colour"):
            asyncio.run(mcp.call_tool("change_note", {"action": "create", "note": {"title": "Hi", "colour": "red"}}))
        assert len(requests) == 1

    def test_awkward_field_names(self, registry: ToolRegistry, mcp: MCPServer, mock_upstream: Upstream) -> None:
        """Test field names that clash with Pydantic or Python internals."""
        requests = mock_upstream(lambda _: httpx2.Response(200, text="ok"))
        names = ["json", "copy", "schema", "self", "model_config", "items"]
        fields = [
            ToolParam(name=name, type=ToolParamType.STRING, description="A value", required=False) for name in names
        ]
        registry.create(
            ToolSpec(
                name="tool",
                description="A tool.",
                method=ToolMethod.POST,
                url="http://upstream:9000/api/x",
                params=[ToolParam(name="body", type=ToolParamType.OBJECT, description="Body", params=fields)],
            )
        )

        arguments = {"body": {name: name for name in names}}
        asyncio.run(mcp.call_tool("tool", arguments))
        assert json.loads(requests[0].content) == arguments

    def test_awkward_param_names(self, registry: ToolRegistry, mcp: MCPServer, mock_upstream: Upstream) -> None:
        """Test parameter names that clash with Pydantic or Python internals."""
        requests = mock_upstream(lambda _: httpx2.Response(200, text="ok"))
        names = ["json", "copy", "schema", "self", "name", "ctx", "arguments", "camelCase"]
        params = [ToolParam(name=name, type=ToolParamType.STRING, description="A value") for name in names]
        registry.create(
            ToolSpec(
                name="tool",
                description="A tool.",
                method=ToolMethod.POST,
                url="http://upstream:9000/api/x",
                params=params,
            )
        )

        (tool,) = asyncio.run(mcp.list_tools())
        assert list(tool.input_schema["properties"]) == names
        asyncio.run(mcp.call_tool("tool", {name: name for name in names}))
        assert json.loads(requests[0].content) == {name: name for name in names}


class TestCall:
    """Unit tests for calling tools."""

    def test_get(self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec) -> None:
        """Test that GET sends arguments as a query string and leaves out optional ones that weren't given."""
        requests = mock_upstream(lambda _: httpx2.Response(200, json={"ok": True}))
        registry.create(tool_spec)

        assert json.loads(asyncio.run(registry.call("get_history", {"hours": 2}))) == {"ok": True}
        assert str(requests[0].url) == "http://upstream:9000/api/history?hours=2"
        assert requests[0].content == b""
        assert "X-Forwarded-Proto" not in requests[0].headers
        assert requests[0].headers["X-API-Key"] == "secret-key"

    def test_post(self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec) -> None:
        """Test that POST sends arguments as a JSON body."""
        requests = mock_upstream(lambda _: httpx2.Response(200, text="done"))
        registry.create(tool_spec.model_copy(update={"method": ToolMethod.POST}))

        assert asyncio.run(registry.call("get_history", {"hours": 2, "sensor": "cpu"})) == "done"
        assert str(requests[0].url) == "http://upstream:9000/api/history"
        assert json.loads(requests[0].content) == {"hours": 2, "sensor": "cpu"}

    @pytest.mark.parametrize(
        ("value", "path"),
        [
            ("abc123", "abc123"),
            ("a b?c#d%2F{x}", "a%20b%3Fc%23d%252F%7Bx%7D"),
            ("é", "%C3%A9"),
            ("...", "..."),
        ],
    )
    def test_path_param(
        self, registry: ToolRegistry, mock_upstream: Upstream, path_spec: ToolSpec, value: str, path: str
    ) -> None:
        """Test that a parameter in the URL is escaped, and only sent there."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(path_spec)

        asyncio.run(registry.call("get_logs", {"container_id": value, "lines": 5}))
        assert requests[0].url.raw_path.decode() == f"/api/containers/{path}/logs?lines=5"
        assert requests[0].headers["X-API-Key"] == "secret-key"

    def test_path_param_post(self, registry: ToolRegistry, mock_upstream: Upstream, path_spec: ToolSpec) -> None:
        """Test that a parameter in the URL is left out of the body, and that booleans are written as in JSON."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        params = [ToolParam(name="container_id", type=ToolParamType.BOOLEAN, description="A flag"), path_spec.params[1]]
        registry.create(path_spec.model_copy(update={"method": ToolMethod.POST, "params": params}))

        asyncio.run(registry.call("get_logs", {"container_id": True, "lines": 5}))
        assert str(requests[0].url) == "http://upstream:9000/api/containers/true/logs"
        assert json.loads(requests[0].content) == {"lines": 5}

    @pytest.mark.parametrize("value", ["", ".", "..", "a/b", "../../admin", "..\\admin", "/"])
    def test_path_param_cannot_change_endpoint(
        self, registry: ToolRegistry, mock_upstream: Upstream, path_spec: ToolSpec, value: str
    ) -> None:
        """Test that an argument can't lead to a different endpoint."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(path_spec)
        with pytest.raises(ToolInvalidError, match="URL"):
            asyncio.run(registry.call("get_logs", {"container_id": value}))
        assert requests == []

    def test_path_params_cannot_combine_into_dots(
        self, registry: ToolRegistry, mock_upstream: Upstream, path_spec: ToolSpec
    ) -> None:
        """Test that arguments that are safe on their own can't make '..' together."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        params = [ToolParam(name=name, type=ToolParamType.STRING, description="Part") for name in ("a", "b")]
        registry.create(path_spec.model_copy(update={"url": "http://upstream:9000/api/x/{a}{b}/y", "params": params}))
        with pytest.raises(ToolInvalidError, match="part of the URL"):
            asyncio.run(registry.call("get_logs", {"a": ".", "b": "."}))
        assert requests == []

    def test_final_url_is_checked(
        self, registry: ToolRegistry, mock_upstream: Upstream, path_spec: ToolSpec, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Test that the address is checked against the allowlist after the arguments are filled in."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(path_spec)
        monkeypatch.setattr(registry, "_allowlist", UrlAllowlist(["http://upstream:9000/api/containers/allowed"]))

        asyncio.run(registry.call("get_logs", {"container_id": "allowed"}))
        with pytest.raises(ToolInvalidError, match="not under an allowed base URL"):
            asyncio.run(registry.call("get_logs", {"container_id": "other"}))
        assert len(requests) == 1

    def test_nested_body(self, registry: ToolRegistry, mock_upstream: Upstream, nested_spec: ToolSpec) -> None:
        """Test that an object's fields are converted, and left out if they weren't given."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(nested_spec)

        asyncio.run(registry.call("change_note", {"action": "update", "note": {"id": "3", "title": "Hi"}}))
        asyncio.run(registry.call("change_note", {"action": "create", "note": {"id": None, "title": "Hi"}}))
        assert [json.loads(request.content) for request in requests] == [
            {"action": "update", "note": {"id": 3, "title": "Hi"}},
            {"action": "create", "note": {"title": "Hi"}},
        ]

    @pytest.mark.parametrize(
        ("note", "message"),
        [
            ("text", "'note' must be of type object"),
            ({}, "Missing argument: note.title"),
            ({"title": "Hi", "id": "x"}, "'note.id' must be of type integer"),
            ({"title": "Hi", "x": 1}, "Unknown arguments: note.x"),
        ],
    )
    def test_invalid_nested_arguments(
        self, registry: ToolRegistry, mock_upstream: Upstream, nested_spec: ToolSpec, note: object, message: str
    ) -> None:
        """Test that errors say which field of an object is wrong."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(nested_spec)
        with pytest.raises(ToolInvalidError, match=message):
            asyncio.run(registry.call("change_note", {"action": "create", "note": note}))
        assert requests == []

    @pytest.mark.parametrize(
        ("arguments", "message"),
        [({}, "Missing argument: hours"), ({"hours": "x"}, "type integer"), ({"hours": 1, "y": 1}, "Unknown")],
    )
    def test_invalid_arguments(
        self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec, arguments: dict, message: str
    ) -> None:
        """Test that invalid arguments are never sent."""
        requests = mock_upstream(lambda _: httpx2.Response(200))
        registry.create(tool_spec)
        with pytest.raises(ToolInvalidError, match=message):
            asyncio.run(registry.call("get_history", arguments))
        assert requests == []

    def test_redirect_is_not_followed(
        self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec
    ) -> None:
        """Test that a redirect can't take a tool outside the allowed base URLs."""
        requests = mock_upstream(lambda _: httpx2.Response(302, headers={"Location": "http://elsewhere/"}))
        registry.create(tool_spec)
        with pytest.raises(ToolCallError, match="HTTP 302: http://elsewhere/"):
            asyncio.run(registry.call("get_history", {"hours": 1}))
        assert len(requests) == 1

    def test_error_status(self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec) -> None:
        """Test that an error includes a limited part of the response."""
        mock_upstream(lambda _: httpx2.Response(500, text="x" * 1000))
        registry.create(tool_spec)
        with pytest.raises(ToolCallError, match=r"HTTP 500: x{500}$"):
            asyncio.run(registry.call("get_history", {"hours": 1}))

    @pytest.mark.parametrize(
        ("error", "message"),
        [(httpx2.ConnectError("refused"), "Could not call .*refused"), (httpx2.ReadTimeout(""), "within 1 seconds")],
    )
    def test_unreachable(
        self, registry: ToolRegistry, mock_upstream: Upstream, tool_spec: ToolSpec, error: Exception, message: str
    ) -> None:
        """Test endpoints that can't be reached."""

        def fail(_: httpx2.Request) -> httpx2.Response:
            raise error

        mock_upstream(fail)
        registry.create(tool_spec)
        with pytest.raises(ToolCallError, match=message):
            asyncio.run(registry.call("get_history", {"hours": 1}))
