"""Unit tests for the root_path_middleware module."""

from unittest.mock import AsyncMock

import pytest

from python_template_server.middleware import RootPathMiddleware


class TestRootPathMiddleware:
    """Unit tests for RootPathMiddleware."""

    @pytest.mark.asyncio
    async def test_sets_root_path(self) -> None:
        """Test that the root path is set in the scope and the app is called."""
        app = AsyncMock()
        middleware = RootPathMiddleware(app, root_path="/api")
        scope = {"type": "http", "path": "/api/health", "root_path": ""}
        receive, send = AsyncMock(), AsyncMock()

        await middleware(scope, receive, send)

        assert scope["root_path"] == "/api"
        assert scope["path"] == "/api/health"
        app.assert_awaited_once_with(scope, receive, send)
