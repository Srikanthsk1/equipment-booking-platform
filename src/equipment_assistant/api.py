"""FastAPI chat backend for the Streamlit interface."""

import json
import logging
from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import FastAPI, Query
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage
from pydantic import BaseModel, Field, model_validator

from equipment_assistant.agent import call_read_tool, load_history, stream_turn

logger = logging.getLogger(__name__)
app = FastAPI(
    title="Equipment Booking Assistant API",
    description="""Private HTTP API used by the Equipment Booking Assistant's Streamlit client.

## Conversation flow
Generate an opaque UUID for a conversation and reuse it as `thread_id` on every
request. Send a `message` to start or continue a turn. `/chat/stream` returns
Server-Sent Events (SSE): `token` events contain assistant text and the final
`done` event contains the complete assistant message and pending approval, if
any. To resolve a pending write, send `resume: true` to approve or `resume: false`
to decline. Each request must contain exactly one of `message` and `resume`.

## Endpoints and access
Conversation endpoints manage chat state; dashboard endpoints provide read-only
inventory and reservation data; `/health` is a process liveness check. Dashboard
data is read from persisted records. `thread_id` identifies conversation state;
it is not authentication or authorization. These endpoints are intended for the
private application network and do not implement end-user authentication.

Reservation timestamps use timezone-aware ISO 8601 values. Dashboard date filters
accept ISO 8601 date or datetime strings.""",
    version="1.0.0",
    redoc_url=None,
)


class ChatRequest(BaseModel):
    """A new chat message or a decision to resume a pending approval."""

    thread_id: UUID = Field(description="Conversation ID to continue.")
    message: str | None = Field(
        default=None, description="New user message. Send this or resume, but not both."
    )
    resume: bool | None = Field(
        default=None, description="Approval decision: true to execute, false to decline."
    )

    @model_validator(mode="after")
    def validate_operation(self) -> "ChatRequest":
        """Require exactly one chat action per request."""
        if (self.message is None) == (self.resume is None):
            raise ValueError("Provide exactly one of message or resume.")
        return self


def message_text(message: object) -> str:
    """Return displayable text from a LangChain message."""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "") for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    return str(content)


def normalize_tool_result(value: object) -> dict:
    """Convert MCP tool output into a JSON-ready response object."""
    if isinstance(value, dict):
        result = value
    elif isinstance(value, str):
        try:
            decoded = json.loads(value)
            result = decoded if isinstance(decoded, dict) else {"items": decoded}
        except json.JSONDecodeError:
            result = {"message": value}
    elif isinstance(value, list):
        result = {"items": value}
        for block in value:
            if isinstance(block, dict) and block.get("type") == "text":
                try:
                    decoded = json.loads(block.get("text", ""))
                    if isinstance(decoded, dict):
                        result = decoded
                        break
                except json.JSONDecodeError:
                    continue
    else:
        result = {"items": []}
    items = result.get("items")
    if isinstance(items, list):
        result["items"] = [
            {key: item for key, item in row.items() if key != "requester_contact"}
            if isinstance(row, dict) else row
            for row in items
        ]
    return result


@app.get(
    "/health",
    tags=["System"],
    summary="Check API health",
    description="Confirm that the FastAPI process is responding. This does not check the database, model provider, or MCP service.",
    responses={
        200: {
            "description": "API process is responding.",
            "content": {"application/json": {"example": {"status": "ok"}}},
        }
    },
)
async def health() -> dict[str, str]:
    """Provide a lightweight container health check."""
    return {"status": "ok"}


@app.get(
    "/chat/{thread_id}",
    tags=["Conversations"],
    summary="Get conversation history",
    description="Return visible user and assistant text messages and any pending write approval. Internal tool-call messages are omitted. An unknown or not-yet-started UUID returns an empty message list.",
    responses={
        200: {
            "description": "Conversation state loaded.",
            "content": {
                "application/json": {
                    "example": {
                        "messages": [
                            {"role": "user", "content": "Is the camera available tomorrow?"},
                            {"role": "assistant", "content": "What time should I check?"},
                        ],
                        "pending_approval": None,
                    }
                }
            },
        }
    },
)
async def get_chat(thread_id: UUID) -> dict:
    """Load the visible message history and pending approval for a thread."""
    history = await load_history(str(thread_id))
    messages = []
    for item in history["messages"]:
        if isinstance(item, HumanMessage):
            messages.append({"role": "user", "content": message_text(item)})
        elif isinstance(item, AIMessage) and not item.tool_calls:
            content = message_text(item)
            if content.strip():
                messages.append({"role": "assistant", "content": content})
    return {
        "messages": messages,
        "pending_approval": history["pending_confirmation"],
    }


@app.get(
    "/dashboard/equipment",
    tags=["Dashboard"],
    summary="List equipment",
    description="Read inventory rows from the MCP service. The response contains an `items` array and pagination metadata (`limit`, `offset`). This endpoint does not modify equipment.",
)
async def dashboard_equipment(
    search: str | None = Query(
        default=None, description="Case-insensitive substring to match against equipment names."
    ),
    category: str | None = Query(
        default=None, description="Case-insensitive substring to match against equipment category."
    ),
    active_only: bool = Query(
        default=False,
        description="When true, include active equipment only; otherwise include active and inactive equipment.",
    ),
    limit: int = Query(default=100, ge=1, le=100, description="Maximum rows to return (1–100)."),
    offset: int = Query(default=0, ge=0, description="Number of matching rows to skip."),
) -> dict:
    """Return a page of equipment inventory, ordered by equipment name."""
    result = await call_read_tool("list_equipment", {
        "search": search, "category": category, "active_only": active_only,
        "limit": limit, "offset": offset,
    })
    return normalize_tool_result(result)


@app.get(
    "/dashboard/reservations",
    tags=["Dashboard"],
    summary="List reservations",
    description="Read reservation rows from the MCP service. The response contains an `items` array and pagination metadata (`limit`, `offset`). Filters are combined when supplied. This endpoint does not create, modify, or cancel reservations.",
)
async def dashboard_reservations(
    status: str | None = Query(
        default=None, description="Filter by reservation status, such as confirmed or cancelled."
    ),
    start_from: str | None = Query(
        default=None,
        description="Return reservations starting on or after this ISO 8601 date or datetime.",
    ),
    end_before: str | None = Query(
        default=None,
        description="Return reservations ending before this ISO 8601 date or datetime.",
    ),
    limit: int = Query(default=100, ge=1, le=100, description="Maximum rows to return (1–100)."),
    offset: int = Query(default=0, ge=0, description="Number of matching rows to skip."),
) -> dict:
    """Return a filtered page of reservation records for the dashboard."""
    result = await call_read_tool("list_reservations", {
        "status": status, "start_from": start_from, "end_before": end_before,
        "limit": limit, "offset": offset,
    })
    return normalize_tool_result(result)


@app.post(
    "/chat/stream",
    tags=["Conversations"],
    summary="Send a message or resume approval",
    description="""Send one user message or continue a conversation after a pending write approval.

The response is an SSE stream with one JSON object per `data:` line:

- `token`: a text fragment in `text`.
- `done`: the complete `assistant_message` and `pending_approval` (an object or null).
- `error`: a stream failure with a human-readable `message`.

Continue reading until the stream closes. A write pauses for approval before it executes.""",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Server-sent events with a JSON object in each `data:` line. Normal completion ends with `done`; stream failures are reported as `error`.",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def stream_chat(request: ChatRequest) -> StreamingResponse:
    """Stream assistant text as SSE and finish with the current approval state."""

    async def events() -> AsyncIterator[str]:
        try:
            async for event in stream_turn(
                str(request.thread_id), message=request.message, resume=request.resume
            ):
                yield f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n"
        except Exception as exc:
            logger.exception(
                "Chat API stream failed",
                extra={"event": "conversation.api_stream.failed",
                       "thread_id": str(request.thread_id),
                       "error_type": type(exc).__name__},
            )
            error = {"type": "error", "message": str(exc)}
            yield f"data: {json.dumps(error, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


