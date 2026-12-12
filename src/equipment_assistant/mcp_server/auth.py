"""Protect the private MCP service and expose its health check."""

import hmac
import logging

from sqlalchemy import text
from starlette.types import ASGIApp, Receive, Scope, Send

from equipment_assistant.db import mcp_session_scope

logger = logging.getLogger(__name__)


class BearerAuth:
    """Require a shared bearer secret for MCP HTTP requests."""

    def __init__(self, app: ASGIApp, token: str):
        """Wrap an ASGI application with bearer authentication."""
        self.app = app
        self.token = token.encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Check authorization and return the database-backed health status."""
        if (scope["type"] == "http" and scope.get("path") == "/health"
                and scope.get("method") == "GET"):
            await self.send_health(send)
            return
        if scope["type"] == "http" and scope.get("path", "").startswith("/mcp"):
            headers = dict(scope.get("headers", []))
            scheme, _, supplied = headers.get(b"authorization", b"").partition(b" ")
            if scheme.lower() != b"bearer" or not self.token:
                logger.warning(
                    "MCP request rejected",
                    extra={"event": "mcp.auth.denied", "path": scope.get("path"),
                           "outcome": "missing_or_invalid_scheme"},
                )
                await self.send_unauthorized(send)
                return
            if not hmac.compare_digest(supplied, self.token):
                logger.warning(
                    "MCP request rejected",
                    extra={"event": "mcp.auth.denied", "path": scope.get("path"),
                           "outcome": "invalid_token"},
                )
                await self.send_unauthorized(send)
                return
        await self.app(scope, receive, send)

    async def send_health(self, send: Send) -> None:
        """Return whether the MCP database is reachable."""
        try:
            with mcp_session_scope() as session:
                session.execute(text("SELECT 1"))
            status, body = 200, b"ok"
        except Exception as exc:
            logger.error(
                "MCP database health check failed",
                extra={"event": "mcp.health.failed", "error_type": type(exc).__name__},
            )
            status, body = 503, b"unavailable"
        await send({"type": "http.response.start", "status": status,
                    "headers": [(b"content-type", b"text/plain"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})

    async def send_unauthorized(self, send: Send) -> None:
        """Return a JSON unauthorized response to an invalid MCP request."""
        body = b'{"detail":"Unauthorized"}'
        await send({"type": "http.response.start", "status": 401,
                    "headers": [(b"content-type", b"application/json"),
                                (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})
