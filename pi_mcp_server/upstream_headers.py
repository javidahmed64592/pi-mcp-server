"""Headers sent to tools' endpoints, such as API keys."""

from typing import Annotated

from pydantic import StringConstraints, TypeAdapter, ValidationError

from pi_mcp_server.url_allowlist import is_under, parse_url

HeaderName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]+$")]
HeaderValue = Annotated[str, StringConstraints(pattern=r"^[\x21-\x7e]([\x20-\x7e]*[\x21-\x7e])?$")]

HEADERS_ADAPTER = TypeAdapter(dict[str, dict[HeaderName, HeaderValue]])


class UpstreamHeaders:
    """Finds the headers to send to a URL.

    These are kept apart from tool definitions, so keys don't end up in tool files, API responses or MCP clients.
    """

    def __init__(self, headers_json: str = "") -> None:
        """Initialize the headers.

        :param str headers_json: JSON object of base URLs, each with an object of headers
        :raise ValueError: If the JSON isn't valid. The message never includes header values.
        """
        try:
            headers = HEADERS_ADAPTER.validate_json(headers_json or "{}")
        except ValidationError:
            msg = 'must be a JSON object such as {"http://my-app:8000/api/": {"X-API-Key": "..."}}'
            raise ValueError(msg) from None  # The original error includes the values
        self._headers = [(parse_url(base_url), values) for base_url, values in headers.items()]

    def for_url(self, url: str) -> dict[str, str]:
        """Get the headers for a URL. If more than one base URL matches, the longest one wins for each header."""
        parsed = parse_url(url)
        matches = [(base_url, values) for base_url, values in self._headers if is_under(parsed, base_url)]
        result: dict[str, str] = {}
        for _, values in sorted(matches, key=lambda match: len(match[0].path.rstrip("/"))):
            result |= {name.lower(): value for name, value in values.items()}
        return result
