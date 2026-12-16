"""Unit tests for the pi_mcp_server.url_allowlist module."""

import pytest

from pi_mcp_server.url_allowlist import UrlAllowlist


class TestUrlAllowlist:
    """Unit tests for the URL allowlist."""

    @pytest.mark.parametrize(
        "url",
        ["http://app:9000/api", "http://app:9000/api/", "http://app:9000/api/metrics", "http://APP:9000/api/metrics"],
    )
    @pytest.mark.parametrize("base_url", ["http://app:9000/api", "http://app:9000/api/"])
    def test_allowed(self, base_url: str, url: str) -> None:
        """Test URLs under a base URL."""
        UrlAllowlist([base_url]).check(url)

    def test_default_port(self) -> None:
        """Test that a default port matches a base URL without one."""
        UrlAllowlist(["http://app"]).check("http://app:80/metrics")

    @pytest.mark.parametrize(
        "url",
        [
            "http://app:9000/other",
            "http://app:9000/apiary",
            "http://app:9001/api/metrics",
            "https://app:9000/api/metrics",
            "http://app.evil.example:9000/api/metrics",
            "http://app:9000@evil.example/api/metrics",
            "http://user@app:9000/api/metrics",
            "http://app:9000/api/../admin",
            "http://app:9000/api/%2e%2e/admin",
            "http://app:9000/api/..\\admin",
            "http://app:9000/api/metrics?x=1",
            "http://app:9000/api/metrics#x",
            "file:///etc/passwd",
            "/api/metrics",
            "http://app:port/api",
        ],
    )
    def test_rejected(self, url: str) -> None:
        """Test URLs that are invalid or not under the base URL."""
        with pytest.raises(ValueError, match="URL"):
            UrlAllowlist(["http://app:9000/api/"]).check(url)

    def test_empty(self) -> None:
        """Test that nothing is allowed by default."""
        with pytest.raises(ValueError, match="none configured"):
            UrlAllowlist([]).check("http://app:9000/api")

    def test_invalid_base_url(self) -> None:
        """Test that an invalid base URL is rejected."""
        with pytest.raises(ValueError, match="Invalid URL"):
            UrlAllowlist(["app:9000"])
