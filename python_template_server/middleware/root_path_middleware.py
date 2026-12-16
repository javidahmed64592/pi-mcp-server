"""Middleware to set the ASGI root path for all requests."""

from starlette.types import ASGIApp, Receive, Scope, Send


class RootPathMiddleware:
    """Middleware to set the ASGI root path for all requests.

    Replaces FastAPI's deprecated `root_path` parameter, which set `scope["root_path"]` on every request. Unlike
    uvicorn's `--root-path` option, this does not prepend the root path to the request path, so requests that already
    include the prefix (e.g. `/api/health` forwarded unchanged by nginx) continue to route correctly.
    """

    def __init__(self, app: ASGIApp, root_path: str) -> None:
        """Initialize the RootPathMiddleware."""
        self.app = app
        self.root_path = root_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Set the root path in the ASGI scope and call the next app."""
        scope["root_path"] = self.root_path
        await self.app(scope, receive, send)
