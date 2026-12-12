# Delivery plan

## 8. Repository structure

```text
src/equipment_assistant/
├── agent/                 # LangGraph workflow, model, and checkpoint access
├── booking/               # Validation and reservation read/write operations
├── mcp_server/            # MCP tool registration and HTTP authentication
├── ui/                    # Streamlit authentication, chat, and dashboard
├── app.py                 # Streamlit entry point
├── config.py              # Environment-backed settings
├── db.py                  # SQLAlchemy engines and session scopes
└── models.py              # Equipment, reservation, and thread models
migrations/                # Database schema revisions
scripts/                   # Bootstrap, seed, and optional manual cleanup commands
docs/                      # Architecture, booking, operations, and delivery notes
```

Keep the MCP server, service, and persistence layers independent of Streamlit so booking rules are centralized and the UI does not issue ad hoc writes.

## 9. Dashboard and interface scope

- Chat interface with conversation history for the current session.
- Equipment list with search/filter and active status.
- Reservation table with equipment, requester, time, and status.
- Date/time and status filters for reservations.
- Clear confirmation and error messages for every write operation.
- Use pagination or bounded queries if the data set grows.
- Do not expose database credentials, API keys, stack traces, or unnecessary personal details in the UI.

## 10. Implementation phases and deliverables

1. **Project setup:** Create the Python environment, dependency lists, separate app/server configuration examples, ignore rules, Streamlit and MCP server skeletons, Dockerfiles, and Docker Compose configuration.
2. **Database foundation:** Define models and migrations for the MCP server; provide a small, clearly identified seed dataset for local demonstration.
3. **Booking service:** Implement availability, create, retrieve, modify, and cancel operations inside the MCP server with validation and transaction-safe conflict prevention.
4. **MCP server:** Register typed reservation and read-only dashboard tools; implement local and hosted connection configuration and return structured results/errors.
5. **LLM and MCP client:** Connect Streamlit to a FastAPI chat API using HTTP and SSE, make MCP tool definitions available to the LLM, forward tool calls, and support clarification and explicit confirmations.
6. **Streamlit UI:** Build the chat experience and equipment/reservation dashboard using only the FastAPI backend.
7. **Container operation:** Use Docker Compose to start Streamlit, FastAPI, the MCP server, and PostgreSQL. Add health checks and service dependencies; persist PostgreSQL data in a named volume; initialize the LangGraph checkpointer tables; keep secrets in environment configuration and out of images/source control.
8. **Verification:** Run the full stack through Docker Compose. Exercise normal flows, invalid inputs, adjacent intervals, overlapping requests, simultaneous booking attempts, modification conflicts, and cancellation behavior. Confirm writes and reads against the database.
9. **Documentation and delivery:** Write Docker-based setup for all services, environment configuration, schema/seed instructions, usage examples, and deployment steps in the README. Deploy the app, MCP server, and database; configure secrets safely; publish the source repository and URL.

## 11. Completion checklist

- [ ] Availability uses current database records.
- [ ] MCP server runs separately and exposes the reservation and dashboard tools.
- [ ] FastAPI connects to the MCP server as a client; reservation writes go through MCP tools.
- [ ] Docker Compose runs Streamlit, FastAPI, MCP server, and PostgreSQL as separate containers; database data persists across restarts.
- [ ] LangGraph conversation checkpoints persist in PostgreSQL tables separate from equipment and reservation records; conversation IDs are scoped safely and a retention policy is defined.
- [ ] Create, retrieve, modify, and cancel operate on persisted reservations.
- [ ] Overlapping active reservations for one item cannot be created, including concurrent attempts.
- [ ] Cancelled reservations do not block availability and remain in history.
- [ ] Ambiguous inputs trigger clarification; changes are confirmed before execution.
- [ ] Dashboard shows equipment and reservation details from the database.
- [ ] README explains local setup and use; no secrets are committed.
- [ ] Public application URL and GitHub repository are ready by the assignment deadline: **13 December 2026, 7:30 PM IST**.

## 12. Decisions to confirm during implementation

- Production container host and networking for Streamlit, MCP server, and PostgreSQL, based on available accounts/credentials.
- Whether users authenticate, and who may view, change, or cancel a reservation.
- Requester fields and the displayed time zone.
- Whether an admin workflow is needed to add/edit equipment and seed initial inventory.
- Any organization-specific reservation policies beyond overlap prevention.

The current implementation supplies a shared-password access gate and requester-name checks as a single-organization baseline. Replace these with the chosen identity and authorization model before exposing reservations to multiple unrelated users or the public internet.

## MCP connection and deployment

- Run the MCP server independently from FastAPI. Docker Compose starts each in its own container; the FastAPI and MCP containers communicate over a private Compose network using Streamable HTTP.
- For separate hosted services, expose the MCP server over a supported network transport such as Streamable HTTP, protect it with authentication, and restrict network access where the platform permits.
- FastAPI hosts the LangGraph workflow and is the only application backend that calls model or MCP services. Streamlit sends chat and dashboard requests over HTTP and receives assistant text over SSE.
- Keep the MCP server's database URL and any authentication secrets in server-side environment configuration. Do not put database credentials in Streamlit browser code or commit them.
- Dashboard reads should go through FastAPI and read-only MCP tools; keep database writes and booking rules inside the MCP server.
- Document how to run both services locally and how to configure their separate deployment settings.

