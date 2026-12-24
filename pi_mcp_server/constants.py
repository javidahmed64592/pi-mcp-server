"""Constants used across the server."""

from python_template_server.constants import ROOT_DIR

PACKAGE_NAME = "pi-mcp-server"
MCP_PATH = "/mcp"

# Environment variables
MCP_TOKEN_ENV = "MCP_TOKEN"  # noqa: S105  # nosec B105 - the variable's name, not a token
TOOLS_DIRECTORY_ENV = "TOOLS_DIRECTORY"
TOOLS_ALLOWED_BASE_URLS_ENV = "TOOLS_ALLOWED_BASE_URLS"
TOOLS_UPSTREAM_HEADERS_ENV = "TOOLS_UPSTREAM_HEADERS"

# Tools
DEFAULT_TOOLS_DIR = ROOT_DIR / "tools"
TOOL_FILE_SUFFIX = ".json"
MAX_ERROR_BODY_LENGTH = 500
