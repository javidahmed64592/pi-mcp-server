"""MCP server using uvicorn."""

from pi_mcp_server.server import PiMcpServer


def run() -> None:
    """Serve the FastAPI application using uvicorn."""
    server = PiMcpServer()
    server.run()
