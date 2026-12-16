"""Allowlist of URLs that tools can call."""

import httpx2


def parse_url(url: str) -> httpx2.URL:
    """Parse a URL, rejecting anything that could make it point somewhere other than where it appears to.

    This uses the HTTP client's own parser, so the URL that gets checked is the URL that gets called.

    :param str url: The URL to parse
    :return httpx2.URL: The parsed URL
    :raise ValueError: If the URL is invalid
    """
    try:
        parsed = httpx2.URL(url)
    except httpx2.InvalidURL as e:
        msg = f"Invalid URL '{url}': {e}"
        raise ValueError(msg) from e

    if parsed.scheme not in ("http", "https") or not parsed.host:
        msg = f"Invalid URL '{url}': must start with http:// or https:// and include a host"
        raise ValueError(msg)
    if parsed.userinfo or parsed.query or parsed.fragment:
        msg = f"Invalid URL '{url}': must not contain credentials, a query string or a fragment"
        raise ValueError(msg)
    if "\\" in parsed.path or ".." in parsed.path.split("/"):
        msg = f"Invalid URL '{url}': must not contain '..' or backslashes"
        raise ValueError(msg)
    return parsed


def is_under(url: httpx2.URL, base_url: httpx2.URL) -> bool:
    """Check whether a URL is a base URL or a path under it."""
    same_origin = (url.scheme, url.host, url.port) == (base_url.scheme, base_url.host, base_url.port)
    base_path = base_url.path.rstrip("/")
    return same_origin and (url.path == base_path or url.path.startswith(f"{base_path}/"))


class UrlAllowlist:
    """Checks tool URLs against a list of base URLs."""

    def __init__(self, base_urls: list[str]) -> None:
        """Initialize the allowlist.

        :param list[str] base_urls: Base URLs that tools can call
        :raise ValueError: If a base URL is invalid
        """
        self._base_urls = [parse_url(base_url) for base_url in base_urls]

    def check(self, url: str) -> None:
        """Check that a tool can call a URL.

        :param str url: The URL to check
        :raise ValueError: If the URL is invalid or not under an allowed base URL
        """
        parsed = parse_url(url)
        if any(is_under(parsed, base_url) for base_url in self._base_urls):
            return

        allowed = ", ".join(str(base_url) for base_url in self._base_urls) or "none configured"
        msg = f"URL '{url}' is not under an allowed base URL ({allowed})"
        raise ValueError(msg)
