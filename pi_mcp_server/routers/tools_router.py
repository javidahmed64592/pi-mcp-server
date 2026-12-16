"""Router for managing tools."""

import json
import logging
from collections.abc import Generator
from contextlib import contextmanager
from typing import Any

from fastapi import HTTPException, Request
from python_template_server.models import ResponseCode
from python_template_server.routers import BaseRouter

from pi_mcp_server.models import ToolListResponse, ToolResponse, ToolSpec, ToolTestResponse
from pi_mcp_server.tool_registry import (
    ToolCallError,
    ToolExistsError,
    ToolInvalidError,
    ToolNotFoundError,
    ToolRegistry,
    ToolsDirectoryError,
)

logger = logging.getLogger(__name__)

HTTP_BAD_GATEWAY = 502


@contextmanager
def _http_errors() -> Generator[None]:
    """Turn registry errors into HTTP responses."""
    try:
        yield
    except ToolNotFoundError as e:
        raise HTTPException(status_code=ResponseCode.NOT_FOUND, detail=str(e)) from e
    except ToolExistsError as e:
        raise HTTPException(status_code=ResponseCode.CONFLICT, detail=str(e)) from e
    except ToolInvalidError as e:
        raise HTTPException(status_code=ResponseCode.BAD_REQUEST, detail=str(e)) from e
    except ToolCallError as e:
        raise HTTPException(status_code=HTTP_BAD_GATEWAY, detail=str(e)) from e
    except ToolsDirectoryError as e:
        raise HTTPException(status_code=ResponseCode.SERVICE_UNAVAILABLE, detail=str(e)) from e
    except OSError as e:
        logger.exception("Could not write to the tools directory")
        raise HTTPException(
            status_code=ResponseCode.INTERNAL_SERVER_ERROR, detail=f"Could not write to the tools directory: {e}"
        ) from e


class ToolsRouter(BaseRouter):
    """Router for the tool endpoints."""

    def configure_router(self, registry: ToolRegistry) -> None:
        """Configure the router with necessary dependencies."""
        self._registry = registry

    def setup_routes(self) -> None:
        """Set up the API routes for the tool endpoints."""
        self.add_route(
            endpoint="",
            handler_function=self.list_tools,
            response_model=ToolListResponse,
            methods=["GET"],
            limited=True,
        )
        self.add_route(
            endpoint="",
            handler_function=self.create_tool,
            response_model=ToolResponse,
            methods=["POST"],
            limited=True,
        )
        self.add_route(
            endpoint="/reload",
            handler_function=self.reload_tools,
            response_model=ToolListResponse,
            methods=["POST"],
            limited=True,
        )
        self.add_route(
            endpoint="/{name}",
            handler_function=self.replace_tool,
            response_model=ToolResponse,
            methods=["PUT"],
            limited=True,
        )
        self.add_route(
            endpoint="/{name}",
            handler_function=self.delete_tool,
            response_model=ToolResponse,
            methods=["DELETE"],
            limited=True,
        )
        self.add_route(
            endpoint="/{name}/test",
            handler_function=self.test_tool,
            response_model=ToolTestResponse,
            methods=["POST"],
            limited=True,
        )

    async def list_tools(self, request: Request) -> ToolListResponse:
        """List all tools, and any tool files that could not be loaded."""
        tools = self._registry.tools
        return ToolListResponse(message=f"Retrieved {len(tools)} tools", tools=tools, errors=self._registry.errors)

    async def create_tool(self, request: Request, spec: ToolSpec) -> ToolResponse:
        """Create a tool and make it available to MCP clients."""
        with _http_errors():
            self._registry.create(spec)
        return ToolResponse(message=f"Created tool '{spec.name}'", tool=spec)

    async def reload_tools(self, request: Request) -> ToolListResponse:
        """Load the tool files again, for example after pulling changes into the tools directory."""
        with _http_errors():
            self._registry.load()
        tools = self._registry.tools
        return ToolListResponse(message=f"Loaded {len(tools)} tools", tools=tools, errors=self._registry.errors)

    async def replace_tool(self, request: Request, name: str, spec: ToolSpec) -> ToolResponse:
        """Replace a tool, renaming it if the new definition has a different name."""
        with _http_errors():
            self._registry.replace(name, spec)
        return ToolResponse(message=f"Updated tool '{spec.name}'", tool=spec)

    async def delete_tool(self, request: Request, name: str) -> ToolResponse:
        """Delete a tool."""
        with _http_errors():
            spec = self._registry.delete(name)
        return ToolResponse(message=f"Deleted tool '{name}'", tool=spec)

    async def test_tool(self, request: Request, name: str, arguments: dict[str, Any]) -> ToolTestResponse:
        """Call a tool with the given arguments and return its result."""
        with _http_errors():
            body = await self._registry.call(name, arguments)
        try:
            result = json.loads(body)
        except json.JSONDecodeError:
            result = body
        return ToolTestResponse(message=f"Tool '{name}' ran successfully", result=result)
