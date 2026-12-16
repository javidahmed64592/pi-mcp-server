"""Unit tests for the pi_mcp_server.models module."""

import pytest
from pydantic import ValidationError

from pi_mcp_server.models import ToolMethod, ToolParam, ToolParamType, ToolSpec

URL = "http://upstream:9000/api/history"


class TestToolSpec:
    """Unit tests for tool definitions."""

    def test_defaults(self) -> None:
        """Test that a minimal tool is a GET that isn't marked as read-only."""
        spec = ToolSpec(name="tool", description="A tool.", url=URL)
        assert spec.method is ToolMethod.GET
        assert spec.enabled
        assert not spec.read_only

    @pytest.mark.parametrize("name", ["", "Tool", "1tool", "my-tool", "../tool", "tool\n", "a" * 65])
    def test_invalid_name(self, name: str) -> None:
        """Test that names that aren't safe as file names are rejected."""
        with pytest.raises(ValidationError):
            ToolSpec(name=name, description="A tool.", url=URL)

    def test_unknown_field(self) -> None:
        """Test that typos in tool files are caught."""
        with pytest.raises(ValidationError):
            ToolSpec.model_validate({"name": "tool", "description": "A tool.", "url": URL, "readonly": True})

    def test_duplicate_params(self) -> None:
        """Test that repeated parameter names are rejected."""
        param = ToolParam(name="hours", type=ToolParamType.INTEGER, description="Hours")
        with pytest.raises(ValidationError, match="must be unique"):
            ToolSpec(name="tool", description="A tool.", url=URL, params=[param, param])


class TestToolParam:
    """Unit tests for tool parameters."""

    @pytest.mark.parametrize("name", ["_hours", "class", "two words", ""])
    def test_invalid_name(self, name: str) -> None:
        """Test that names that can't be used as arguments are rejected."""
        with pytest.raises(ValidationError):
            ToolParam(name=name, type=ToolParamType.INTEGER, description="Hours")
