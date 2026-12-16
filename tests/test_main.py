"""Unit tests for the pi_mcp_server.main module."""

from unittest.mock import patch

from pi_mcp_server.main import run


def test_run() -> None:
    """Test that the server is created and run."""
    with patch("pi_mcp_server.main.PiMcpServer") as mock_server:
        run()

    mock_server.return_value.run.assert_called_once()
