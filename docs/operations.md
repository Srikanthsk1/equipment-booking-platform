# Operations and deployment

## Memory, privacy, and operations

- Conversation state is persisted by `langgraph-checkpoint-postgres` in PostgreSQL checkpoint tables, separate from `equipment` and `reservations`. Each conversation uses an opaque random `thread_id`, carried in a signed URL token so a browser reload can resume its checkpointed messages. The signing secret is generated in memory and changes when the app restarts, so old conversation links stop working after a restart. Treat conversation links as private bearer links.
- Checkpoint tables are initialized by the one-shot `migrate` service through `scripts/bootstrap_db.py`; application replicas do not race to run schema setup. The app uses a bounded asynchronous PostgreSQL connection pool and strict MessagePack deserialization.
- Configure database TLS and managed backups for hosted deployments. This app does not automatically delete conversation checkpoints; they remain in PostgreSQL until removed through a separate database maintenance process. Do not treat a checkpoint as reservation truth.
- Never commit `.env`. Use the hosting platform's secret manager for production and rotate database and MCP credentials.

## Structured logs

Application services and maintenance scripts emit one JSON log record per line to standard output/error. Common fields are `timestamp`, `level`, `service`, `logger`, `message`, and `event`; selected records also include safe context such as `thread_id`, `tool_name`, `outcome`, `duration_ms`, `count`, or `error_type`. User prompts, passwords, MCP tokens, database URLs, and requester contact details are not included in structured context fields.

Set `LOG_LEVEL` in `.env` to `DEBUG`, `INFO`, `WARNING`, or `ERROR`; the default is `INFO`. With Docker Compose, view logs using `docker compose logs -f app api mcp`. Each service writes JSON to its container logs so a log collector can parse the records directly.

## Deployment and access control

The Compose configuration is a self-contained single-organization starting point with no end-user login. Reservation retrieval, modification, and cancellation require the requester name to match, but this is not per-user identity or authorization. Before public or multi-tenant deployment, integrate an identity provider, scope each conversation and reservation operation to the authenticated user/organization, restrict dashboard data by that scope, configure TLS at the ingress and database, and add backups, monitoring, rate limits, and a conversation deletion policy. The MCP service uses a shared bearer token for service-to-service authentication; keep it private and do not expose the MCP service publicly without production authentication and network controls.

## Database changes

Edit models and add Alembic revisions under `migrations/versions/`. Run the bootstrap command so schema changes and runtime-role grants are applied together:

```sh
uv run python scripts/bootstrap_db.py
```

The initial migration creates the `btree_gist` extension and an exclusion constraint for half-open `[start, end)` active reservation ranges. On managed PostgreSQL, ensure the extension is permitted before deployment.

