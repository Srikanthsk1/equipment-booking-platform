# Equipment Booking and Reservation Assistant

A Python application built with **uv**, Streamlit, FastAPI, LangGraph, MCP, SQLAlchemy, and PostgreSQL. Streamlit is a UI-only container and sends chat and dashboard requests to a private FastAPI service. FastAPI runs the LangGraph agent, calls the configured model provider and MCP, and streams chat replies using server-sent events. A separate MCP service owns booking operations and is the only application service that reads or writes equipment and reservation records. LangGraph conversation checkpoints are stored in separate PostgreSQL checkpoint tables.

## Requirements

- Python 3.12 or 3.13
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- Docker Compose for the containerized setup
- An API key for the selected hosted model provider, or a running Ollama server

## Quick start with Docker Compose

1. Copy the environment template and generate unique secrets:

   ```sh
   cp .env.example .env
   ```

   Generate secret values with `openssl rand -hex 32` and use distinct values for database passwords and `MCP_AUTH_TOKEN`.
2. Edit `.env`. Set distinct strong passwords for the PostgreSQL administrator, MCP database role, and app/checkpoint role; make their URLs match; set `MCP_AUTH_TOKEN` and the API key for the provider selected by `MODEL_PROVIDER`. Use URL-safe alphanumeric database passwords or percent-encode reserved characters in connection URLs. LiteLLM connects to Anthropic, OpenAI, Groq, Gemini via Google AI Studio, or Ollama. The example uses Groq with `MODEL_PROVIDER=groq`, `MODEL_NAME=openai/gpt-oss-120b`, and `GROQ_API_KEY`. The UI has no user login; do not expose it publicly without adding authentication and authorization.
3. Start the services:

   ```sh
   docker compose up --build
   ```

   Compose starts PostgreSQL, runs the Alembic schema migration and LangGraph checkpoint initialization once, then starts the private MCP service, FastAPI chat API, and Streamlit app.
4. Open [http://localhost:8501](http://localhost:8501) and use the Chat or Dashboard view.

Stop with `docker compose down`. The named `postgres_data` volume keeps database data when containers stop. `docker compose down -v` deletes that volume and its data.

## Local development with uv

Create `.env` as above, but use `localhost` for database and MCP hostnames. Start PostgreSQL (for example, `docker compose up -d db`), then run:

```sh
uv sync
uv run python scripts/bootstrap_db.py
```

Run each service in its own terminal. Start the MCP server:

```sh
uv run python -m equipment_assistant.mcp_server
```

Start the FastAPI chat API:

```sh
uv run uvicorn equipment_assistant.api:app --host 127.0.0.1 --port 8001
```

Then start Streamlit:

```sh
uv run streamlit run src/equipment_assistant/app.py
```

After the services are running, add the small demonstration inventory:

```sh
uv run python scripts/seed_equipment.py
```

With Compose, run it using the migration administrator credentials:

```sh
docker compose run --rm migrate uv run python scripts/seed_equipment.py
```

The MCP service listens on port 8000, the FastAPI chat API on port 8001, and the Streamlit app on port 8501. MCP stays private to the Compose network. The FastAPI docs are available locally at [http://localhost:8081/docs](http://localhost:8081/docs); its host port is bound to localhost only. Streamlit sends chat requests to FastAPI, which streams model text back over SSE. MCP calls use the bearer token configured in `MCP_AUTH_TOKEN`.

For local database inspection with a tool such as DBeaver, PostgreSQL is bound to `127.0.0.1:5433` on the host and remains on port `5432` inside Compose.

## Models and agent behavior

LangGraph manages the agent loop, checkpointed conversation state, MCP tool routing, and write approvals. LiteLLM provides the model integration and `MODEL_PROVIDER` selects the backend:

| Provider  | Settings                                                            |
| --------- | ------------------------------------------------------------------- |
| Anthropic | `MODEL_PROVIDER=anthropic`, `MODEL_NAME`, `ANTHROPIC_API_KEY` |
| OpenAI    | `MODEL_PROVIDER=openai`, `MODEL_NAME`, `OPENAI_API_KEY`       |
| Groq      | `MODEL_PROVIDER=groq`, `MODEL_NAME`, `GROQ_API_KEY`           |
| Gemini    | `MODEL_PROVIDER=gemini`, `MODEL_NAME`, `GEMINI_API_KEY`       |
| Ollama    | `MODEL_PROVIDER=ollama`, `MODEL_NAME`, `OLLAMA_BASE_URL`      |

Before a create, modify, or cancel tool call runs, LangGraph interrupts the workflow and Streamlit displays the proposed action for explicit approval. The PostgreSQL exclusion constraint is the final protection against overlapping active reservations, including concurrent requests. All reservation timestamps must be timezone-aware ISO 8601 values; the assistant interprets user-local times using `APP_TIMEZONE`.

## MCP tools

- `check_availability`: item and interval lookup; returns availability and overlapping intervals.
- `create_reservation`: creates an active reservation after app confirmation and transactional overlap enforcement.
- `get_reservation`: retrieves a reservation after requester-name verification.
- `modify_reservation`: updates allowed fields after confirmation and requester-name verification.
- `cancel_reservation`: marks the record cancelled after confirmation and requester-name verification.
- `list_equipment`: read-only inventory query with filters and bounded pagination.
- `list_reservations`: read-only dashboard query with filters and bounded pagination.

The dashboard reads through the MCP list tools. No LLM prompt or chat history is treated as proof of availability or a successful write.

See [operations and deployment](docs/operations.md) for conversation cleanup, privacy, access control, and database change guidance.

For the AWS EC2 deployment guide (Docker Compose, DuckDNS, Nginx, and HTTPS), see [the AWS deployment guide](docs/free-deployment.md). AWS Free Tier eligibility and credits depend on account age and usage; this is not a guaranteed permanently free host.

## Documentation

- [README](README.md) — project overview, setup, model configuration, and MCP tools.
- [Implementation plan](implementation-plan.md) — index to the design and delivery documents.
- [Environment configuration](docs/environment-configuration.md) — `.env` variables, database URLs, provider keys, and Compose/local networking.
- [Architecture](docs/architecture.md) — system components, request flow, and conversation memory.
- [Booking design](docs/booking-design.md) — reservation rules, data model, and MCP tool behavior.
- [Delivery plan](docs/delivery-plan.md) — repository structure, implemented capabilities, and deployment considerations.
- [Operations](docs/operations.md) — privacy, logging, access control, and database changes.
- [AWS deployment guide](docs/free-deployment.md) — EC2, Docker Compose, DuckDNS, Nginx, HTTPS, and reservation smoke tests.
