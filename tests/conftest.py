"""Pytest fixtures for the application's unit tests."""

from collections.abc import Callable, Generator
from functools import partial
from pathlib import Path

import httpx2
import pytest
from fastapi.testclient import TestClient
from mcp.server import MCPServer
from python_template_server.models import RateLimitConfigModel

from pi_mcp_server.models import PiMcpServerConfig, ToolMethod, ToolParam, ToolParamType, ToolSpec
from pi_mcp_server.server import PiMcpServer
from pi_mcp_server.tool_registry import ToolRegistry
from pi_mcp_server.upstream_headers import UpstreamHeaders
from pi_mcp_server.url_allowlist import UrlAllowlist

BASE_URL = "http://upstream:9000/api/"

type Upstream = Callable[[Callable[[httpx2.Request], httpx2.Response]], list[httpx2.Request]]


@pytest.fixture
def tools_directory(tmp_path: Path) -> Path:
    """Provide a temporary tools directory."""
    return tmp_path / "tools"


@pytest.fixture
def tool_spec() -> ToolSpec:
    """Provide a tool with a required and an optional parameter."""
    return ToolSpec(
        name="get_history",
        description="Get recent readings.",
        url="http://upstream:9000/api/history",
        params=[
            ToolParam(name="hours", type=ToolParamType.INTEGER, description="How far back to look"),
            ToolParam(name="sensor", type=ToolParamType.STRING, description="Sensor name", required=False),
        ],
        read_only=True,
    )


@pytest.fixture
def path_spec() -> ToolSpec:
    """Provide a tool with a parameter in its URL."""
    return ToolSpec(
        name="get_logs",
        description="Get a container's logs.",
        url="http://upstream:9000/api/containers/{container_id}/logs",
        params=[
            ToolParam(name="container_id", type=ToolParamType.STRING, description="Container ID"),
            ToolParam(name="lines", type=ToolParamType.INTEGER, description="How many lines", required=False),
        ],
    )


@pytest.fixture
def nested_spec() -> ToolSpec:
    """Provide a tool with an object in its body."""
    return ToolSpec(
        name="change_note",
        description="Change a note.",
        method=ToolMethod.POST,
        url="http://upstream:9000/api/notes/",
        params=[
            ToolParam(name="action", type=ToolParamType.STRING, description="What to do"),
            ToolParam(
                name="note",
                type=ToolParamType.OBJECT,
                description="The note",
                params=[
                    ToolParam(name="id", type=ToolParamType.INTEGER, description="Note ID", required=False),
                    ToolParam(name="title", type=ToolParamType.STRING, description="Title"),
                ],
            ),
        ],
    )


@pytest.fixture
def mcp() -> MCPServer:
    """Provide an MCP server."""
    return MCPServer("test")


@pytest.fixture
def registry(mcp: MCPServer, tools_directory: Path) -> ToolRegistry:
    """Provide an empty, loaded registry."""
    registry = ToolRegistry(
        mcp=mcp,
        directory=tools_directory,
        allowlist=UrlAllowlist([BASE_URL]),
        headers=UpstreamHeaders(f'{{"{BASE_URL}": {{"X-API-Key": "secret-key"}}}}'),
        timeout_seconds=1,
    )
    registry.load()
    return registry


@pytest.fixture
def mock_upstream(monkeypatch: pytest.MonkeyPatch) -> Upstream:
    """Provide a function that replaces tools' endpoints with a handler and returns the requests it receives."""

    def install(handler: Callable[[httpx2.Request], httpx2.Response]) -> list[httpx2.Request]:
        requests: list[httpx2.Request] = []

        def record(request: httpx2.Request) -> httpx2.Response:
            requests.append(request)
            return handler(request)

        monkeypatch.setattr(
            "pi_mcp_server.tool_registry.httpx2.AsyncClient",
            partial(httpx2.AsyncClient, transport=httpx2.MockTransport(record)),
        )
        return requests

    return install


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tools_directory: Path) -> PiMcpServer:
    """Provide a server with an empty tools directory."""
    monkeypatch.setenv("TOOLS_DIRECTORY", str(tools_directory))
    monkeypatch.setenv("TOOLS_ALLOWED_BASE_URLS", BASE_URL)
    return PiMcpServer(config=PiMcpServerConfig(rate_limit=RateLimitConfigModel(enabled=False)))


@pytest.fixture
def client(server: PiMcpServer) -> Generator[TestClient]:
    """Provide a client for a running server."""
    with TestClient(server.app, base_url="http://localhost:8000", follow_redirects=False) as client:
        yield client
