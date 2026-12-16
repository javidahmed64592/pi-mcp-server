"""Integration tests for the pi_mcp_server.server module."""

from pathlib import Path
from typing import Any

import httpx2
import pytest
from fastapi.testclient import TestClient
from python_template_server.models import ResponseCode

from pi_mcp_server.models import PiMcpServerConfig, ToolSpec
from pi_mcp_server.server import PiMcpServer
from tests.conftest import Upstream

HTTP_MISDIRECTED_REQUEST = 421
HEADERS = {"Authorization": "Bearer test-token", "Accept": "application/json, text/event-stream"}


def mcp_request(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build the body of an MCP request."""
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}


def list_tool_names(client: TestClient) -> list[str]:
    """List tools the way an MCP client does."""
    response = client.post("/mcp", headers=HEADERS, json=mcp_request("tools/list"))
    assert response.status_code == ResponseCode.OK
    return [tool["name"] for tool in response.json()["result"]["tools"]]


class TestStartup:
    """Tests for the environment variables."""

    @pytest.mark.parametrize("token", ["", "  "])
    def test_missing_token(self, monkeypatch: pytest.MonkeyPatch, token: str) -> None:
        """Test that the server doesn't start without a token."""
        monkeypatch.setenv("MCP_TOKEN", token)
        with pytest.raises(SystemExit):
            PiMcpServer(config=PiMcpServerConfig())

    def test_invalid_base_url(self, monkeypatch: pytest.MonkeyPatch, tools_directory: Path) -> None:
        """Test that the server doesn't start with an invalid base URL."""
        monkeypatch.setenv("TOOLS_DIRECTORY", str(tools_directory))
        monkeypatch.setenv("TOOLS_ALLOWED_BASE_URLS", "upstream:9000")
        with pytest.raises(SystemExit):
            PiMcpServer(config=PiMcpServerConfig())

    def test_invalid_headers(
        self, monkeypatch: pytest.MonkeyPatch, tools_directory: Path, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Test that the server doesn't start with invalid headers, and doesn't log them."""
        monkeypatch.setenv("TOOLS_DIRECTORY", str(tools_directory))
        monkeypatch.setenv("TOOLS_UPSTREAM_HEADERS", '{"http://upstream:9000/": "secret-key"}')
        with pytest.raises(SystemExit):
            PiMcpServer(config=PiMcpServerConfig())
        assert "Invalid TOOLS_UPSTREAM_HEADERS" in caplog.text
        assert "secret-key" not in caplog.text

    def test_validate_config(self, server: PiMcpServer) -> None:
        """Test that the tools section is optional."""
        assert server.validate_config({}) == PiMcpServerConfig()


class TestMcpAccess:
    """Tests for who can reach the MCP endpoint."""

    @pytest.mark.parametrize("path", ["/mcp", "/api/mcp"])
    @pytest.mark.parametrize("authorization", [None, "", "Bearer", "Bearer wrong", "test-token", "Bearer tést"])
    def test_invalid_token(self, client: TestClient, path: str, authorization: str | None) -> None:
        """Test that every path to the endpoint needs the token."""
        headers = [(b"Accept", HEADERS["Accept"].encode())]
        if authorization is not None:
            headers.append((b"Authorization", authorization.encode()))
        response = client.post(path, headers=headers, json=mcp_request("tools/list"))
        assert response.status_code == ResponseCode.UNAUTHORIZED

    @pytest.mark.parametrize(
        ("host", "status"),
        [
            ("mcp.example.com", ResponseCode.OK),
            ("localhost:8000", ResponseCode.OK),
            ("evil.example", HTTP_MISDIRECTED_REQUEST),
        ],
    )
    def test_host(self, monkeypatch: pytest.MonkeyPatch, tools_directory: Path, host: str, status: int) -> None:
        """Test that only the proxy's hostname and local hosts are accepted."""
        monkeypatch.setenv("TOOLS_DIRECTORY", str(tools_directory))
        monkeypatch.setenv("NGINX_PROXY_URL", "https://mcp.example.com")
        server = PiMcpServer(config=PiMcpServerConfig())
        headers = HEADERS | {"Host": host, "X-Forwarded-Proto": "https"}
        with TestClient(server.app) as client:
            response = client.post("/mcp", headers=headers, json=mcp_request("tools/list"))
        assert response.status_code == status

    def test_static_files_do_not_hide_endpoint(
        self, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, tools_directory: Path
    ) -> None:
        """Test that the endpoint still works once there's a dashboard."""
        (tmp_path / "static").mkdir()
        (tmp_path / "static" / "index.html").write_text("dashboard")
        monkeypatch.setenv("TOOLS_DIRECTORY", str(tools_directory))
        monkeypatch.setattr("python_template_server.template_server.TemplateServer.static_dir_exists", True)
        original = PiMcpServer._setup_routes

        def setup_routes(server: PiMcpServer) -> None:
            server.static_dir = tmp_path / "static"
            original(server)

        monkeypatch.setattr(PiMcpServer, "_setup_routes", setup_routes)
        with TestClient(PiMcpServer(config=PiMcpServerConfig()).app, base_url="http://localhost:8000") as client:
            assert client.get("/").text == "dashboard"
            assert list_tool_names(client) == []


class TestMcpTools:
    """Tests for using tools through the MCP endpoint."""

    def test_tools_follow_api(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test that changes made over the API reach MCP clients without a restart."""
        body = tool_spec.model_dump(mode="json")
        client.post("/api/tools", json=body)
        assert list_tool_names(client) == ["get_history"]
        client.put("/api/tools/get_history", json=body | {"name": "renamed"})
        assert list_tool_names(client) == ["renamed"]
        client.delete("/api/tools/renamed")
        assert list_tool_names(client) == []

    def test_tools_survive_restart(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test that a new server loads the saved tools."""
        client.post("/api/tools", json=tool_spec.model_dump(mode="json"))
        with TestClient(PiMcpServer(config=PiMcpServerConfig()).app, base_url="http://localhost:8000") as restarted:
            assert list_tool_names(restarted) == ["get_history"]

    def test_call(self, client: TestClient, mock_upstream: Upstream, tool_spec: ToolSpec) -> None:
        """Test successful and failed calls."""
        client.post("/api/tools", json=tool_spec.model_dump(mode="json"))
        call = mcp_request("tools/call", {"name": "get_history", "arguments": {"hours": 1}})

        mock_upstream(lambda _: httpx2.Response(200, text='{"temperature": 50}'))
        result = client.post("/mcp", headers=HEADERS, json=call).json()["result"]
        assert result["content"] == [{"type": "text", "text": '{"temperature": 50}'}]
        assert not result.get("isError")

        mock_upstream(lambda _: httpx2.Response(500, text="broken"))
        result = client.post("/mcp", headers=HEADERS, json=call).json()["result"]
        assert result["isError"]
        assert "HTTP 500: broken" in result["content"][0]["text"]
