"""Unit tests for the pi_mcp_server.upstream_headers module."""

import json

import pytest

from pi_mcp_server.upstream_headers import UpstreamHeaders


class TestUpstreamHeaders:
    """Unit tests for the headers sent to tools' endpoints."""

    def test_only_sent_under_base_url(self) -> None:
        """Test that a key doesn't reach any other server or path."""
        headers = UpstreamHeaders('{"http://app:9000/api/": {"X-API-Key": "secret"}}')
        assert headers.for_url("http://app:9000/api/metrics") == {"x-api-key": "secret"}
        for url in ("http://app:9000/apiary", "http://app:9001/api/metrics", "http://other:9000/api/metrics"):
            assert headers.for_url(url) == {}

    def test_longest_base_url_wins(self) -> None:
        """Test that a more specific base URL overrides a header, whatever its case or position."""
        values = {
            "http://app:9000/api/admin/": {"x-api-key": "admin"},
            "http://app:9000/api/": {"X-API-Key": "general", "X-Client": "tools"},
        }
        headers = UpstreamHeaders(json.dumps(values))
        assert headers.for_url("http://app:9000/api/admin/users") == {"x-api-key": "admin", "x-client": "tools"}

    def test_empty(self) -> None:
        """Test that no headers are sent by default."""
        assert UpstreamHeaders().for_url("http://app:9000/api") == {}

    @pytest.mark.parametrize(
        "headers_json",
        [
            "secret",
            '["secret"]',
            '{"http://app:9000/": "secret"}',
            '{"http://app:9000/": {"X-API-Key": {"secret": 1}}}',
            '{"http://app:9000/": {"X API Key": "secret"}}',
            '{"http://app:9000/": {"X-API-Key": "secret\\r\\nX-Other: 1"}}',
            '{"app:9000": {"X-API-Key": "secret"}}',
        ],
    )
    def test_invalid(self, headers_json: str) -> None:
        """Test that invalid settings are rejected without revealing a value."""
        with pytest.raises(ValueError, match=r"must be a JSON object|Invalid URL") as error:
            UpstreamHeaders(headers_json)
        assert "secret" not in str(error.value)
