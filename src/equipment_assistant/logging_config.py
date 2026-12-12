"""JSON logging configuration shared by application services and scripts."""

import json
import logging
import os
from datetime import UTC, datetime
from typing import Any

from equipment_assistant.config import get_settings

_CONTEXT_FIELDS = (
    "event", "thread_id", "tool_name", "operation", "outcome", "duration_ms",
    "error_type", "count", "status_code", "path", "database_role",
)
_configured_service: str | None = None


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line."""

    def __init__(self, service: str) -> None:
        super().__init__()
        self.service = service

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ).replace("+00:00", "Z"),
            "level": record.levelname,
            "service": self.service,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for field in _CONTEXT_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                entry[field] = value
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, ensure_ascii=False, default=str)


def configure_logging(service: str) -> None:
    """Configure root logging for JSON output to the container's standard stream."""
    global _configured_service
    root = logging.getLogger()
    if _configured_service == service and root.handlers:
        return
    level_name = os.getenv("LOG_LEVEL", get_settings().log_level).upper()
    level = getattr(logging, level_name, logging.INFO)
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter(service))

    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
    _configured_service = service
