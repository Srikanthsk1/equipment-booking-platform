"""Build the LangGraph conversation and approval workflow."""

from typing import Any

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode
from langgraph.types import interrupt

from equipment_assistant.agent.model import create_model
from equipment_assistant.agent.prompt import load_system_prompt
from equipment_assistant.config import get_settings

WRITE_TOOLS = {"create_reservation", "modify_reservation", "cancel_reservation"}
KNOWN_TOOLS = WRITE_TOOLS | {
    "check_availability", "get_reservation", "list_equipment", "list_reservations"
}
class AgentState(MessagesState):
    """Conversation state with the latest write approval decision."""

    approved: bool


def short_tool_name(name: str) -> str:
    """Remove an MCP server prefix from a known tool name."""
    for tool_name in KNOWN_TOOLS:
        if name == tool_name or name.endswith(f"_{tool_name}"):
            return tool_name
    return name


def create_graph(tools: list[Any], checkpointer: AsyncPostgresSaver):
    """Compile a graph that pauses before all reservation writes."""
    model = create_model().bind_tools(tools)
    tool_node = ToolNode(tools, handle_tool_errors=True)
    prompt_template = load_system_prompt()

    async def call_model(state: AgentState) -> dict:
        """Ask the configured model to respond or select an MCP tool."""
        settings = get_settings()
        prior = state["messages"][-settings.max_chat_messages:]
        prompt = prompt_template.format(timezone=settings.app_timezone)
        system = SystemMessage(content=prompt)
        answer = None
        async for chunk in model.astream([system, *prior]):
            answer = chunk if answer is None else answer + chunk
        if answer is None:
            return {}
        return {"messages": [answer]}

    def after_model(state: AgentState) -> str:
        """Route tool calls through approval when any call writes data."""
        last = state["messages"][-1]
        if not isinstance(last, AIMessage) or not last.tool_calls:
            return END
        if any(short_tool_name(call["name"]) in WRITE_TOOLS for call in last.tool_calls):
            return "approval"
        return "tools"

    async def approval(state: AgentState) -> dict:
        """Pause the graph until the user approves a proposed write."""
        last = state["messages"][-1]
        write_calls = [call for call in last.tool_calls
                       if short_tool_name(call["name"]) in WRITE_TOOLS]
        approved = interrupt({
            "kind": "write_confirmation",
            "message": "Review the proposed reservation change and confirm before execution.",
            "actions": [{"tool": short_tool_name(call["name"]), "arguments": call["args"]}
                        for call in write_calls],
        })
        if approved is True:
            return {"approved": True}
        denied = [ToolMessage(
            content="The user declined this change. Do not retry unless asked again.",
            tool_call_id=call["id"],
        ) for call in last.tool_calls]
        return {"approved": False, "messages": denied}

    def after_approval(state: AgentState) -> str:
        """Execute approved tools or return to the model after a decline."""
        return "tools" if state.get("approved") else "agent"

    graph = StateGraph(AgentState)
    graph.add_node("agent", call_model)
    graph.add_node("approval", approval)
    graph.add_node("tools", tool_node)
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", after_model)
    graph.add_conditional_edges("approval", after_approval)
    graph.add_edge("tools", "agent")
    return graph.compile(checkpointer=checkpointer)
