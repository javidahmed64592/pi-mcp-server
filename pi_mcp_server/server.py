"""MCP server module."""

import logging
import os
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import FastAPI
from mcp.server import MCPServer
from mcp.server.transport_security import TransportSecuritySettings
from python_template_server.routers import BaseRouter
from python_template_server.template_server import TemplateServer
from starlette.routing import Route

from pi_mcp_server.constants import (
    DEFAULT_TOOLS_DIR,
    MCP_PATH,
    MCP_TOKEN_ENV,
    PACKAGE_NAME,
    TOOLS_ALLOWED_BASE_URLS_ENV,
    TOOLS_DIRECTORY_ENV,
    TOOLS_UPSTREAM_HEADERS_ENV,
)
from pi_mcp_server.mcp_token_auth import McpTokenAuth
from pi_mcp_server.models import PiMcpServerConfig
from pi_mcp_server.routers import ToolsRouter
from pi_mcp_server.tool_registry import ToolRegistry
from pi_mcp_server.upstream_headers import UpstreamHeaders
from pi_mcp_server.url_allowlist import UrlAllowlist

logger = logging.getLogger(__name__)


class PiMcpServer(TemplateServer):
    """FastAPI server with an MCP endpoint whose tools are managed over HTTP."""

    def __init__(self, config: PiMcpServerConfig | None = None) -> None:
        """Initialize the PiMcpServer.

        :param PiMcpServerConfig | None config: Optional pre-loaded configuration
        :raise SystemExit: If the environment variables are missing or invalid
        """
        self.mcp_token = os.getenv(MCP_TOKEN_ENV, "").strip()
        if not self.mcp_token:
            logger.error("%s is not set. Generate one with: openssl rand -hex 32", MCP_TOKEN_ENV)
            sys.exit(1)

        self.mcp = MCPServer(PACKAGE_NAME)
        self.config: PiMcpServerConfig
        super().__init__(package_name=PACKAGE_NAME, config=config)

    @asynccontextmanager
    async def lifespan(self, app: FastAPI) -> AsyncGenerator[None]:
        """Run the MCP session manager while the server is running."""
        async with self.mcp.session_manager.run():
            yield

    @property
    def routers(self) -> list[BaseRouter]:
        """Define the API routers for the server.

        :return list[BaseRouter]: List of API routers
        """
        tools_router = ToolsRouter(prefix="/tools")
        tools_router.configure_router(registry=self.tool_registry)
        return [tools_router]

    def validate_config(self, config_data: dict[str, Any]) -> PiMcpServerConfig:
        """Validate configuration data against the PiMcpServerConfig model.

        :param dict config_data: The configuration data to validate
        :return PiMcpServerConfig: The validated configuration model
        """
        return PiMcpServerConfig.model_validate(config_data)

    def _setup_routes(self) -> None:
        """Set up the MCP endpoint and API routes.

        The MCP endpoint comes first, because the static files mounted at `/` would otherwise hide it.
        """
        self.tool_registry = self._create_tool_registry()
        self.tool_registry.load()
        self._setup_mcp_endpoint()
        super()._setup_routes()

    def _create_tool_registry(self) -> ToolRegistry:
        """Create the tool registry from the environment variables and configuration."""
        base_urls = [url.strip() for url in os.getenv(TOOLS_ALLOWED_BASE_URLS_ENV, "").split(",") if url.strip()]
        if not base_urls:
            logger.warning("%s is not set, so no tools can be used", TOOLS_ALLOWED_BASE_URLS_ENV)

        try:
            allowlist = UrlAllowlist(base_urls)
        except ValueError:
            logger.exception("Invalid %s", TOOLS_ALLOWED_BASE_URLS_ENV)
            sys.exit(1)

        try:
            headers = UpstreamHeaders(os.getenv(TOOLS_UPSTREAM_HEADERS_ENV, "").strip())
        except ValueError as e:
            logger.error("Invalid %s: %s", TOOLS_UPSTREAM_HEADERS_ENV, e)  # noqa: TRY400
            sys.exit(1)

        return ToolRegistry(
            mcp=self.mcp,
            directory=Path(os.getenv(TOOLS_DIRECTORY_ENV) or DEFAULT_TOOLS_DIR),
            allowlist=allowlist,
            headers=headers,
            timeout_seconds=self.config.tools.timeout_seconds,
        )

    def _setup_mcp_endpoint(self) -> None:
        """Add the MCP endpoint, protected by a bearer token.

        Requests are stateless, so clients aren't affected when the server restarts.
        """
        allowed_hosts = ["127.0.0.1:*", "localhost:*"]
        allowed_origins = ["http://127.0.0.1:*", "http://localhost:*"]
        if self.nginx_proxy_url:
            allowed_hosts.append(urlsplit(self.nginx_proxy_url).netloc)
            allowed_origins.append(self.nginx_proxy_url.rstrip("/"))

        mcp_app = self.mcp.streamable_http_app(
            streamable_http_path=MCP_PATH,
            json_response=True,
            stateless_http=True,
            transport_security=TransportSecuritySettings(
                enable_dns_rebinding_protection=True,
                allowed_hosts=allowed_hosts,
                allowed_origins=allowed_origins,
            ),
        )
        for route in mcp_app.routes:
            if isinstance(route, Route):
                self.app.router.routes.append(Route(route.path, endpoint=McpTokenAuth(route.app, self.mcp_token)))

        logger.info("MCP endpoint: %s | allowed hosts=%s", MCP_PATH, allowed_hosts)
