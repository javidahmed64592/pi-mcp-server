"""Bearer token check for the MCP endpoint."""

import hmac
import logging

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)


class McpTokenAuth:
    """ASGI wrapper that requires a bearer token.

    This wraps the MCP endpoint itself instead of matching on the request path in middleware. The server's root path
    means the endpoint answers on both `/mcp` and `/api/mcp`, and a path check could miss one of them.
    """

    def __init__(self, app: ASGIApp, token: str) -> None:
        """Initialize the wrapper.

        :param ASGIApp app: The application to protect
        :param str token: The token clients must send
        """
        self.app = app
        self._expected = f"Bearer {token}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Pass the request on only if it carries the right token."""
        authorization = Headers(scope=scope).get("authorization", "")
        if not hmac.compare_digest(authorization.encode(), self._expected):
            logger.warning("Rejected MCP request without a valid token")
            response = JSONResponse(
                status_code=401,
                content={"detail": "Missing or invalid token"},
                headers={"WWW-Authenticate": "Bearer"},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
