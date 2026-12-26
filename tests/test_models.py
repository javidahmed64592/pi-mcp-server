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

    @pytest.mark.parametrize(
        ("url", "param", "message"),
        [
            (f"{URL}/{{id}}", {"name": "other"}, r"contains \{id\}, but there is no parameter"),
            (f"{URL}/{{}}", {"name": "id"}, r"contains \{\}, but there is no parameter"),
            (f"{URL}/{{id}}", {"name": "id", "required": False}, "must be required"),
            (f"{URL}/{{id", {"name": "id"}, "brace"),
            (f"{URL}/id}}", {"name": "id"}, "brace"),
            (
                URL,
                {"name": "id", "type": "object", "params": [{"name": "x", "type": "string", "description": "X"}]},
                "Use POST",
            ),
        ],
    )
    def test_invalid_param_location(self, url: str, param: dict, message: str) -> None:
        """Test parameters that can't be sent where the tool puts them."""
        param = {"type": "string", "description": "A value"} | param
        with pytest.raises(ValidationError, match=message):
            ToolSpec.model_validate({"name": "tool", "description": "A tool.", "url": url, "params": [param]})

    def test_object_in_url(self) -> None:
        """Test that an object can't be part of the URL."""
        field = ToolParam(name="x", type=ToolParamType.STRING, description="X")
        param = ToolParam(name="id", type=ToolParamType.OBJECT, description="ID", params=[field])
        with pytest.raises(ValidationError, match="can't be an object"):
            ToolSpec(name="tool", description="A tool.", method=ToolMethod.POST, url=f"{URL}/{{id}}", params=[param])


class TestToolParam:
    """Unit tests for tool parameters."""

    @pytest.mark.parametrize("name", ["_hours", "class", "two words", ""])
    def test_invalid_name(self, name: str) -> None:
        """Test that names that can't be used as arguments are rejected."""
        with pytest.raises(ValidationError):
            ToolParam(name=name, type=ToolParamType.INTEGER, description="Hours")

    def test_fields(self) -> None:
        """Test that only objects have fields, which need unique names."""
        field = ToolParam(name="title", type=ToolParamType.STRING, description="Title")
        with pytest.raises(ValidationError, match="at least one field"):
            ToolParam(name="note", type=ToolParamType.OBJECT, description="Note")
        with pytest.raises(ValidationError, match="Only an object"):
            ToolParam(name="note", type=ToolParamType.STRING, description="Note", params=[field])
        with pytest.raises(ValidationError, match="must be unique"):
            ToolParam(name="note", type=ToolParamType.OBJECT, description="Note", params=[field, field])

    def test_fields_are_only_saved_for_objects(self) -> None:
        """Test that the files of tools without objects don't change."""
        param = ToolParam(name="title", type=ToolParamType.STRING, description="Title")
        assert "params" not in param.model_dump()
