# AI Equipment Booking and Reservation Assistant

## Implementation Plan

This document describes the current application architecture and booking flows. The repository contains a runnable Compose stack; identity-provider integration and production hardening remain deployment considerations.

## 1. Project goal

Build a Streamlit application where a user can use natural language to check equipment availability and create, view, modify, or cancel equipment reservations. Every booking decision must use persisted database records. Conflicting reservations must be rejected reliably.

## 2. Proposed technology choices

- **Language, dependency management, and UI:** Python 3.12 with uv and Streamlit.
- **Database:** PostgreSQL, with SQLAlchemy for database access and migrations for schema changes.
- **Agent framework:** LangGraph for the agent loop, conversation state, tool routing, and explicit confirmation steps. Keep the underlying model provider configurable.
- **Conversation memory:** LangGraph PostgreSQL checkpointer. Store checkpointed conversation state in dedicated LangGraph tables in PostgreSQL, separate from equipment and reservation tables.
- **LLM:** LiteLLM supplies Anthropic, OpenAI, Groq, Ollama, and other supported models through LangChain. The model handles language and tool selection; it does not access PostgreSQL directly.
- **Chat API:** FastAPI receives chat requests from Streamlit and streams assistant text using server-sent events. It hosts the LangGraph workflow and connects to the MCP service.
- **MCP server:** A separate Python MCP server process/service that exposes the equipment and reservation tools. The FastAPI backend acts as its MCP client; the server owns booking logic and database access.
- **Containers:** Docker Compose with separate containers for Streamlit, the FastAPI chat API, the MCP server, and PostgreSQL.
- **Configuration:** Environment variables loaded locally from `.env`; never commit secrets.
- **Deployment:** Docker Compose provides a self-contained stack for local development and a single-host deployment. The AWS EC2 deployment guide describes a small demo setup; the Compose database is local to the host rather than a managed PostgreSQL service.

LangGraph is the agent orchestration framework in this design: it manages the conversation workflow and routes model-proposed actions to MCP tools. Keep the graph bounded to the equipment assistant's workflow—clarify missing booking details, request confirmation for writes, execute the MCP operation, and present its result. The model provider remains a separate configuration choice.

PostgreSQL is proposed because reservations are relational records and transactions can protect booking operations. It will also persist LangGraph conversation checkpoints in separate tables. The database reservation records, rather than the LLM or chat history, remain the source of truth for booking decisions.

## 3. High-level architecture

```mermaid
flowchart TD
    U[User] -->|Natural-language request or dashboard action| UI[Streamlit chat and dashboard]
    UI --> APP[Streamlit backend and conversation layer]
    APP -->|HTTP request and SSE response| API[FastAPI chat API]
    API -->|Request and conversation state| AGENT[LangGraph agent workflow]
    AGENT <-->|Checkpoint and resume by thread_id| MEM[LangGraph PostgreSQL checkpointer]
    MEM -->|Conversation checkpoint tables| DB[(PostgreSQL)]
    AGENT -->|Model prompt and available tool schemas| LLM[Configurable chat model]
    LLM -->|Reply or selected tool plus arguments| AGENT
    AGENT -->|Reply, clarification, or confirmed tool request| API
    API <-->|MCP client request and structured result| MCP[MCP server process or service]

    subgraph MCPTools[Registered MCP tools]
        T1[check_availability]
        T2[create_reservation]
        T3[get_reservation]
        T4[modify_reservation]
        T5[cancel_reservation]
        T6[list_equipment]
        T7[list_reservations]
    end

    MCP --> MCPTools
    MCPTools -->|Booking commands and reservation lookup| SVC[Booking service]
    SVC --> VALID[Validate inputs, permissions, and booking rules]
    VALID -->|Read or transactional write| REPO[Repository and database access]
    REPO <-->|SQL queries and persisted rows| DB[(PostgreSQL)]
    REPO --> VALID
    VALID --> SVC
    SVC --> MCPTools
    MCPTools --> MCP

    T6 -->|Read equipment inventory| READ[Read-only dashboard queries]
    T7 -->|Read reservation rows and filters| READ
    READ --> REPO

    API -->|Stream assistant text| APP
    APP -->|Render assistant result and refresh view| UI
    UI -->|Display chat, equipment, and reservations| U
```

### How to read the diagram

1. The user sends a natural-language request in chat or uses a dashboard control. For chat, Streamlit sends an HTTP request to FastAPI; FastAPI passes it to the LangGraph workflow and streams response text back using SSE.
2. LangGraph provides the available tool schemas to the configured chat model. The model either responds, asks for missing information, or proposes a tool name and arguments. LangGraph controls the next step, including pausing for user confirmation before a write. The agent does not access the booking database; FastAPI uses a limited connection for conversation checkpoints only.
3. The FastAPI backend, acting as the MCP client, sends a tool call to the separate MCP server and returns the structured result to the conversation. The MCP server advertises the registered tools and dispatches each call to its handler.
4. Reservation tools call the booking service. The service validates inputs and business rules, then uses repository/database access to read or update PostgreSQL. Writes happen transactionally, so availability is checked again as part of creating or changing a reservation.
5. LangGraph saves and resumes conversation state through its PostgreSQL checkpointer, keyed by a conversation `thread_id`. Checkpoint tables are separate from booking tables; they hold the chat/workflow state, not authoritative reservation data.
6. Equipment and reservation listing tools use read-only queries for the dashboard. Streamlit requests dashboard data from FastAPI; FastAPI calls MCP and returns the data for Streamlit to render.

The arrows show that booking decisions and persisted data belong to the server side. The Streamlit app must not write reservation records directly, and the LLM must not claim a booking succeeded without a successful MCP/service result. The MCP server connects to PostgreSQL using its own server-side credentials.

The FastAPI/LangGraph service uses its own server-side database connection for checkpoint storage. Configure it with least-privilege access to the checkpoint tables, separate from the MCP server's booking database access. Never send database credentials to the browser.

### Conversation memory

- Store conversation checkpoints in PostgreSQL using LangGraph's PostgreSQL checkpointer. Use a dedicated schema or clearly named checkpointer tables, kept separate from `equipment` and `reservations`.
- Assign a stable, opaque `thread_id` to each conversation and pass it to every graph invocation so LangGraph can resume that conversation. Do not use a user-supplied name or contact detail as the thread ID.
- Persist only the state needed to continue the conversation, such as recent messages, unresolved booking fields, and whether a write is awaiting confirmation. Avoid storing unnecessary requester contact details in chat state.
- Use the supported LangGraph PostgreSQL checkpointer package (`langgraph-checkpoint-postgres`) and a managed connection pool for the app service. Use TLS for hosted database connections, keep connection strings in server-side secrets, and set pool limits/timeouts to match the hosting platform.
- Initialize checkpointer tables through a controlled deployment or startup setup step before serving traffic. Do not let every application replica race to perform schema setup at runtime. Back up the checkpoint database/tables and document restore procedures.
- Enable LangGraph's strict MessagePack deserialization setting (or an explicit allowlist of safe message types) for checkpoint data. Treat database access as sensitive because checkpoints contain conversation content.
- Decide how long to keep conversation threads and checkpoints. The current app does not prune them automatically; remove expired data through a separate database maintenance process and monitor checkpoint table growth.
- Treat memory as context only. Before reporting or changing a reservation, call the appropriate MCP tool to read current persisted data. A checkpoint must never be used as proof that a reservation exists or that a write succeeded.
- Define authenticated ownership and retention/deletion behavior before public deployment. If users are not authenticated, scope thread IDs to the app session and do not allow users to choose another thread ID.
