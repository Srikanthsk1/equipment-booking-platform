"""Run the authenticated equipment booking MCP server."""

import logging

import uvicorn

from equipment_assistant.config import get_settings
from equipment_assistant.logging_config import configure_logging
from equipment_assistant.mcp_server.auth import BearerAuth
from equipment_assistant.mcp_server.tools import server


def main() -> None:
    """Start the MCP HTTP service after validating its shared secret."""
    configure_logging("mcp-server")
    settings = get_settings()
    if not settings.mcp_auth_token:
        raise RuntimeError("MCP_AUTH_TOKEN must be configured.")
    app = BearerAuth(server.http_app(), settings.mcp_auth_token)
    logging.getLogger(__name__).info(
        "MCP service starting",
        extra={"event": "service.started", "outcome": "configured"},
    )
    uvicorn.run(
        app, host=settings.mcp_host, port=settings.mcp_port, proxy_headers=False, log_config=None
    )


if __name__ == "__main__":
    main()
