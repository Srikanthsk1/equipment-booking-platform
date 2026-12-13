# Delivery and repository guide

This document describes the implementation currently present in the repository and the remaining considerations for a hosted deployment.

## Repository structure

```text
src/equipment_assistant/
├── agent/                 # LangGraph workflow, model selection, and checkpoint access
├── booking/               # Validation and reservation read/write operations
├── mcp_server/            # MCP tool registration and bearer-token authentication
├── ui/                    # Streamlit chat, dashboard, and signed conversation links
├── api.py                 # FastAPI chat, history, and dashboard endpoints
├── app.py                 # Streamlit entry point
├── config.py              # Environment-backed settings
├── db.py                  # SQLAlchemy engines and session scopes
└── models.py              # Equipment, reservation, and conversation metadata
migrations/                # Alembic schema revisions
scripts/                   # Database bootstrap and demo inventory seeding
docs/                      # Architecture, booking, operations, and deployment guides
```

## Runtime services

`docker-compose.yml` starts PostgreSQL, the migration/bootstrap job, the MCP server, the FastAPI service, and Streamlit. PostgreSQL stores equipment, reservations, conversation metadata, and separate LangGraph checkpoint tables. The MCP service owns booking database access. FastAPI hosts the LangGraph workflow, accesses checkpoint storage, calls MCP, and streams chat output to Streamlit as server-sent events. Streamlit sends chat and dashboard requests to FastAPI.

The Compose network keeps MCP private. FastAPI is published only on host loopback at `127.0.0.1:8081`, PostgreSQL at `127.0.0.1:5433`, while Streamlit is published on `8501` for local use. For internet hosting, bind Streamlit to `127.0.0.1:8501:8501` and put a TLS reverse proxy in front of it. Do not open database, MCP, or API ports to the internet.

## Implemented capabilities

- Check availability and create, retrieve, modify, or cancel reservations through MCP tools.
- Require an explicit LangGraph approval step before reservation writes.
- Require timezone-aware ISO 8601 timestamps and normalize booking times to UTC.
- Enforce non-overlapping active reservation intervals in PostgreSQL; adjacent half-open intervals are allowed.
- List equipment and reservations for the Streamlit dashboard with bounded pagination and filters.
- Persist agent conversation checkpoints in PostgreSQL and initialize them through the one-shot bootstrap service.
- Configure Anthropic, OpenAI, Groq, Gemini, or Ollama through environment settings.
- Seed a small demo inventory with `scripts/seed_equipment.py`.

## Local development

Use Python 3.12 or 3.13, uv, and PostgreSQL. Copy `.env.example` to `.env`, changing database URLs to `localhost` and supplying a supported model credential. Run `uv sync`, start PostgreSQL, and run `uv run python scripts/bootstrap_db.py`. Start the MCP server, FastAPI (`uv run uvicorn equipment_assistant.api:app --host 127.0.0.1 --port 8001`), and Streamlit (`uv run streamlit run src/equipment_assistant/app.py`) in separate terminals. The optional demo dataset is loaded with `uv run python scripts/seed_equipment.py`.

For the containerized quick start and AWS deployment, see the [README](../README.md) and [AWS EC2 deployment guide](free-deployment.md).

## Access and hosting limits

The Streamlit UI has no end-user login. MCP calls are protected by a shared bearer token between services, and reservation retrieval, modification, and cancellation check a requester name; neither provides user-level authorization. Signed conversation links allow browser reloads to resume a conversation and should be treated as private. Before using this application with unrelated users or sensitive reservation data, add end-user authentication and authorization, scope dashboard results and conversation threads by identity, and define retention and deletion procedures. See [operations](operations.md) for database and logging guidance.

## Remaining deployment work

- Configure TLS at the public ingress and decide on stable conversation-signing secret management if conversation links must survive app restarts.
- Set up off-instance database backups, monitoring, log retention, and a restore procedure.
- Define who may view equipment and reservation data, and implement per-user or per-organization access controls if required.
- Monitor AWS Free Tier eligibility, credits, and resource charges; EC2 hosting and model-provider usage are not guaranteed to remain free.
