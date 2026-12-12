"""HTTP and formatting helpers for the Streamlit interface."""

import json
from datetime import datetime
from typing import Any, Callable
from zoneinfo import ZoneInfo

import httpx
import streamlit as st

from equipment_assistant.config import get_settings

settings = get_settings()


def get_chat_history(thread_id: str) -> dict:
    """Fetch one conversation's history and pending approval from the API."""
    response = httpx.get(
        f"{settings.chat_api_url}/chat/{thread_id}",
        timeout=httpx.Timeout(10.0, connect=5.0),
    )
    response.raise_for_status()
    return response.json()


def get_dashboard_data(resource: str, params: dict[str, Any]) -> dict:
    """Fetch dashboard data from the backend API."""
    if resource not in {"equipment", "reservations"}:
        raise ValueError("Unsupported dashboard resource.")
    response = httpx.get(
        f"{settings.chat_api_url}/dashboard/{resource}",
        params=params,
        timeout=httpx.Timeout(20.0, connect=5.0),
    )
    response.raise_for_status()
    return response.json()


def stream_chat_api(
    thread_id: str,
    *,
    message: str | None = None,
    resume: bool | None = None,
    on_token: Callable[[str], None] | None = None,
) -> dict:
    """Send a chat request to FastAPI and consume its server-sent events."""
    payload: dict[str, Any] = {"thread_id": thread_id}
    if message is not None:
        payload["message"] = message
    if resume is not None:
        payload["resume"] = resume
    timeout = httpx.Timeout(connect=10.0, read=None, write=10.0, pool=10.0)
    result = None
    with httpx.stream(
        "POST", f"{settings.chat_api_url}/chat/stream", json=payload, timeout=timeout
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            if event.get("type") == "token" and on_token:
                on_token(event.get("text", ""))
            elif event.get("type") == "done":
                result = event
            elif event.get("type") == "error":
                raise RuntimeError(event.get("message", "Chat request failed."))
    if result is None:
        raise RuntimeError("Chat API closed the stream before completing the request.")
    return result


def local_times(items: list[dict]) -> list[dict]:
    """Format reservation timestamps in the configured display timezone."""
    zone = ZoneInfo(settings.app_timezone)
    display_items = []
    for source in items:
        item = dict(source)
        for field in ("start_at", "end_at", "created_at"):
            value = item.get(field)
            if value:
                try:
                    parsed = datetime.fromisoformat(value)
                    item[field] = parsed.astimezone(zone).strftime("%Y-%m-%d %H:%M %Z")
                except (TypeError, ValueError):
                    pass
        display_items.append(item)
    return display_items


