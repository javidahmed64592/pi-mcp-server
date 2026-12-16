"""Integration tests for the tool endpoints."""

from pathlib import Path
from stat import S_IFDIR
from unittest.mock import MagicMock, patch

import httpx2
from fastapi.testclient import TestClient
from python_template_server.models import ResponseCode

from pi_mcp_server.models import ToolSpec
from tests.conftest import Upstream

HTTP_BAD_GATEWAY = 502


def create(client: TestClient, spec: ToolSpec) -> None:
    """Create a tool over the API."""
    response = client.post("/api/tools", json=spec.model_dump(mode="json"))
    assert response.status_code == ResponseCode.OK


class TestToolEndpoints:
    """Integration tests for managing tools."""

    def test_lifecycle(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test creating, listing, replacing and deleting a tool."""
        create(client, tool_spec)
        assert client.get("/api/tools").json()["tools"] == [tool_spec.model_dump(mode="json")]

        body = tool_spec.model_copy(update={"name": "renamed"}).model_dump(mode="json")
        response = client.put("/api/tools/get_history", json=body)
        assert response.json()["tool"]["name"] == "renamed"

        assert client.delete("/api/tools/renamed").status_code == ResponseCode.OK
        assert client.get("/api/tools").json()["tools"] == []

    def test_errors(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test the status codes for tools that can't be created, replaced, deleted or tested."""
        body = tool_spec.model_dump(mode="json")
        create(client, tool_spec)
        assert client.post("/api/tools", json=body).status_code == ResponseCode.CONFLICT

        response = client.post("/api/tools", json=body | {"name": "other", "url": "http://elsewhere/"})
        assert response.status_code == ResponseCode.BAD_REQUEST
        assert "not under an allowed base URL" in response.json()["detail"]

        assert client.put("/api/tools/missing", json=body).status_code == ResponseCode.NOT_FOUND
        assert client.delete("/api/tools/missing").status_code == ResponseCode.NOT_FOUND
        assert client.post("/api/tools/missing/test", json={}).status_code == ResponseCode.NOT_FOUND
        assert client.post("/api/tools/get_history/test", json={}).status_code == ResponseCode.BAD_REQUEST

    def test_unwritable_directory(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test that a tool that can't be saved isn't registered."""
        with patch("pathlib.Path.write_text", side_effect=PermissionError("denied")):
            response = client.post("/api/tools", json=tool_spec.model_dump(mode="json"))
        assert response.status_code == ResponseCode.INTERNAL_SERVER_ERROR
        assert "denied" in response.json()["detail"]
        assert client.get("/api/tools").json()["tools"] == []

    def test_reload(self, client: TestClient, tools_directory: Path, tool_spec: ToolSpec) -> None:
        """Test that files added outside the API are picked up."""
        (tools_directory / "get_history.json").write_text(tool_spec.model_dump_json())
        (tools_directory / "broken.json").write_text("{")

        response = client.post("/api/tools/reload").json()
        assert [tool["name"] for tool in response["tools"]] == ["get_history"]
        assert [error["file"] for error in response["errors"]] == ["broken.json"]

    def test_reload_replaced_directory(self, client: TestClient, tool_spec: ToolSpec) -> None:
        """Test that a deleted directory is reported and the loaded tools are kept."""
        create(client, tool_spec)
        with patch("pathlib.Path.stat", return_value=MagicMock(st_nlink=0, st_mode=S_IFDIR)):
            response = client.post("/api/tools/reload")
        assert response.status_code == ResponseCode.SERVICE_UNAVAILABLE
        assert "Restart the container" in response.json()["detail"]
        assert [tool["name"] for tool in client.get("/api/tools").json()["tools"]] == ["get_history"]

    def test_run(self, client: TestClient, mock_upstream: Upstream, tool_spec: ToolSpec) -> None:
        """Test running a tool that returns JSON, text and an error, even while it's disabled."""
        create(client, tool_spec.model_copy(update={"enabled": False}))

        mock_upstream(lambda _: httpx2.Response(200, json=[1, 2]))
        assert client.post("/api/tools/get_history/test", json={"hours": 1}).json()["result"] == [1, 2]

        mock_upstream(lambda _: httpx2.Response(200, text="plain text"))
        assert client.post("/api/tools/get_history/test", json={"hours": 1}).json()["result"] == "plain text"

        mock_upstream(lambda _: httpx2.Response(503, text="down"))
        response = client.post("/api/tools/get_history/test", json={"hours": 1})
        assert response.status_code == HTTP_BAD_GATEWAY
        assert "HTTP 503: down" in response.json()["detail"]
