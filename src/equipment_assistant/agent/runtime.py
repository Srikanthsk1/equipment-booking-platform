"""Run booking conversations and read-only dashboard tools."""

import logging
import os
from collections.abc import AsyncIterator
from time import perf_counter
from typing import Any

from fastmcp.client import Client
from langchain_core.messages import AIMessage
from langchain.mcp import MCPAdapter
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command

from equipment_assistant.agent.checkpoint import get_checkpoint_pool
from equipment_assistant.agent.graph import create_graph, short_tool_name
from equipment_assistant.config import get_settings
from equipment_assistant.db import app_session_scope
from equipment_assistant.models import ConversationThread

logger = logging.getLogger(__name__)


def create_mcp_adapter() -> MCPAdapter:
    """Create an authenticated LangChain adapter for the booking MCP service."""
    settings = get_settings()
    client = Client(settings.mcp_server_url, auth=settings.mcp_auth_token)
    return MCPAdapter(client)


def touch_thread(thread_id: str) -> None:
    """Create a metadata record for a thread if one does not exist."""
    with app_session_scope() as session:
        thread = session.get(ConversationThread, thread_id)
        if thread is None:
            session.add(ConversationThread(id=thread_id))


def save_pending_confirmation(thread_id: str, pending: Any) -> None:
    """Store the current approval request for the conversation thread."""
    with app_session_scope() as session:
        thread = session.get(ConversationThread, thread_id)
        if thread:
            thread.pending_confirmation = pending


async def stream_turn(
    thread_id: str,
    message: str | None = None,
    resume: bool | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream assistant text and return the resulting approval state."""
    started_at = perf_counter()
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    touch_thread(thread_id)
    async with create_mcp_adapter() as adapter:
        tools = await adapter.list_tools()
        saver = AsyncPostgresSaver(await get_checkpoint_pool())
        graph = create_graph(tools, saver)
        config = {"configurable": {"thread_id": thread_id}}
        if resume is None:
            if not message:
                raise ValueError("A new user message is required to start a turn.")
            graph_input = {"messages": [("human", message)]}
        else:
            graph_input = Command(resume=resume)

        async for event in graph.astream_events(graph_input, config=config, version="v2"):
            if event.get("event") != "on_chat_model_stream":
                continue
            chunk = event.get("data", {}).get("chunk")
            content = getattr(chunk, "content", "")
            if isinstance(content, str) and content:
                yield {"type": "token", "text": content}
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") == "text":
                        text = part.get("text", "")
                        if text:
                            yield {"type": "token", "text": text}

        snapshot = await graph.aget_state(config)
        values = snapshot.values or {}
        pending = next(
            (interrupt.value for task in snapshot.tasks
             for interrupt in task.interrupts),
            None,
        )
        save_pending_confirmation(thread_id, pending)
        messages = values.get("messages", [])
        answer = next(
            (item for item in reversed(messages)
             if isinstance(item, AIMessage)),
            None,
        )
        content = getattr(answer, "content", "") if answer else ""
        if isinstance(content, list):
            content = "\n".join(
                part.get("text", "") for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        logger.info(
            "Conversation stream completed",
            extra={"event": "conversation.turn.completed", "thread_id": thread_id,
                   "outcome": "approval_required" if pending else "completed",
                   "duration_ms": round((perf_counter() - started_at) * 1000, 2)},
        )
        yield {
            "type": "done",
            "pending_approval": pending,
            "assistant_message": content if isinstance(content, str) else str(content),
        }


async def call_read_tool(tool_name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Call a read-only MCP tool for dashboard data."""
    logger.info(
        "Dashboard read requested",
        extra={"event": "dashboard.read.started", "tool_name": tool_name},
    )
    async with create_mcp_adapter() as adapter:
        tools = await adapter.list_tools()
        selected = next(
            (tool for tool in tools if short_tool_name(tool.name) == tool_name), None
        )
        if selected is None:
            raise RuntimeError(f"MCP tool {tool_name} is not available.")
        result = await selected.ainvoke(arguments or {})
        logger.info(
            "Dashboard read completed",
            extra={"event": "dashboard.read.completed", "tool_name": tool_name,
                   "outcome": "success"},
        )
        return result


async def load_history(thread_id: str) -> dict[str, Any]:
    """Load checkpointed messages and any pending approval for a conversation."""
    saver = AsyncPostgresSaver(await get_checkpoint_pool())
    checkpoint = await saver.aget_tuple({"configurable": {"thread_id": thread_id}})
    with app_session_scope() as session:
        thread = session.get(ConversationThread, thread_id)
        pending = thread.pending_confirmation if thread else None
    messages = (
        checkpoint.checkpoint.get("channel_values", {}).get("messages", [])
        if checkpoint else []
    )
    return {"messages": messages, "pending_confirmation": pending}
