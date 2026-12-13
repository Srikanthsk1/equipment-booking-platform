# Environment configuration

Docker Compose reads configuration from the project-root `.env` file. Start from the committed template:

```sh
cp .env.example .env
chmod 600 .env
```

Edit `.env` locally or on the EC2 host. Do not commit it, paste its contents into chat, or include real credentials in screenshots or documentation. Keep each variable name in the file only once. If a key or password was exposed, revoke or rotate it.

## Database settings

The Compose stack uses one PostgreSQL container and three database roles: an administrator for setup/migrations, a restricted MCP role for booking operations, and an app role for conversation/checkpoint storage.

| Variable | Purpose |
| --- | --- |
| `POSTGRES_DB` | Database created when the PostgreSQL volume is initialized. Default: `equipment_booking`. |
| `POSTGRES_USER` | Initial PostgreSQL administrator role. Default: `equipment_admin`. |
| `POSTGRES_PASSWORD` | Password for the initial administrator role. Set a unique, strong value. |
| `MCP_DB_USER` / `MCP_DB_PASSWORD` | Restricted role and password used by the MCP booking service. |
| `APP_DB_USER` / `APP_DB_PASSWORD` | Restricted role and password used for app/checkpoint data. |
| `MIGRATION_DATABASE_URL` | Administrator connection used by database bootstrap and demo seeding. |
| `DATABASE_URL` | MCP connection to PostgreSQL. |
| `APP_DATABASE_URL` | SQLAlchemy connection used for app metadata. |
| `CHECKPOINT_DATABASE_URL` | LangGraph PostgreSQL checkpoint connection. |

For Compose, the URLs must use hostname `db` and the matching role, password, and database name. The passwords embedded in each URL must match the separate password variables. If a password includes URL-reserved characters, percent-encode it in the URL; URL-safe hexadecimal passwords avoid that issue. Example shape (replace every placeholder):

```dotenv
POSTGRES_DB=equipment_booking
POSTGRES_USER=equipment_admin
POSTGRES_PASSWORD=REPLACE_WITH_UNIQUE_URL_SAFE_PASSWORD
MCP_DB_USER=equipment_mcp
MCP_DB_PASSWORD=REPLACE_WITH_ANOTHER_UNIQUE_URL_SAFE_PASSWORD
APP_DB_USER=equipment_app
APP_DB_PASSWORD=REPLACE_WITH_A_THIRD_UNIQUE_URL_SAFE_PASSWORD

MIGRATION_DATABASE_URL=postgresql+psycopg://equipment_admin:REPLACE_WITH_ADMIN_PASSWORD@db:5432/equipment_booking
DATABASE_URL=postgresql+psycopg://equipment_mcp:REPLACE_WITH_MCP_PASSWORD@db:5432/equipment_booking
APP_DATABASE_URL=postgresql+psycopg://equipment_app:REPLACE_WITH_APP_PASSWORD@db:5432/equipment_booking
CHECKPOINT_DATABASE_URL=postgresql://equipment_app:REPLACE_WITH_APP_PASSWORD@db:5432/equipment_booking?sslmode=disable
```

Changing `.env` does not change the password of a role in an already initialized PostgreSQL volume. The PostgreSQL image uses `POSTGRES_PASSWORD` when the data directory is first created. The bootstrap job updates the MCP and app role passwords from its environment; change the administrator role password in PostgreSQL itself before replacing it in `.env`. Do not delete the `postgres_data` volume as a credential workaround unless its data can be discarded.

## MCP service authentication

| Variable | Purpose |
| --- | --- |
| `MCP_AUTH_TOKEN` | Shared bearer secret used by FastAPI and the private MCP service. Use a long random value and keep it private. |
| `MCP_SERVER_URL` | MCP endpoint. Compose sets the API's value to `http://mcp:8000/mcp`; for running the API directly on the host, use `http://localhost:8000/mcp`. |

Generate a token without putting it in shell history:

```sh
openssl rand -hex 32
```

The MCP service is not published to the host in the provided Compose file. Do not expose port 8000 publicly.

## Model provider settings

Set one provider in `MODEL_PROVIDER`, its model identifier in `MODEL_NAME`, and the matching key. The model must support tool calling for reservation workflows.

| Provider | Configuration |
| --- | --- |
| Groq | `MODEL_PROVIDER=groq`, `MODEL_NAME` set to a current Groq tool-calling model, and `GROQ_API_KEY` set to a valid Groq API key. |
| OpenAI | `MODEL_PROVIDER=openai`, `MODEL_NAME` set to a supported model, and `OPENAI_API_KEY` set. |
| Anthropic | `MODEL_PROVIDER=anthropic`, `MODEL_NAME` set to a supported model, and `ANTHROPIC_API_KEY` set. |
| Gemini | `MODEL_PROVIDER=gemini`, `MODEL_NAME` set to a supported model, and `GEMINI_API_KEY` set. |
| Ollama | `MODEL_PROVIDER=ollama`, `MODEL_NAME` set to an installed model, and `OLLAMA_BASE_URL` set to the Ollama server URL. |

Only the selected provider's credential is required. The other provider key variables can be blank. In Compose, `OLLAMA_BASE_URL` defaults to `http://host.docker.internal:11434`; the Ollama server must be reachable from the Docker host. For a native local run, use the URL reachable from that machine, commonly `http://localhost:11434`.

If the API logs report `401 Unauthorized` or `Invalid API Key`, verify the provider name and model, update the matching key, and recreate the API container so it reads the updated environment:

```sh
sudo docker compose config --quiet
sudo docker compose up -d --force-recreate api
sudo docker compose logs --tail=100 api
```

To check that a Groq key is present without displaying it:

```sh
sudo docker compose exec api sh -lc 'test -n "$GROQ_API_KEY" && echo "GROQ_API_KEY is set" || echo "GROQ_API_KEY is missing"'
```

An environment-only change does not require rebuilding the image. See the [AWS deployment guide](free-deployment.md) for deployment troubleshooting.

## Application settings

| Variable | Purpose | Default |
| --- | --- | --- |
| `APP_TIMEZONE` | IANA time zone used to interpret and display user-facing dates. | `Asia/Kolkata` |
| `APP_TITLE` | Streamlit page title. | `Equipment Booking Assistant` |
| `MAX_CHAT_MESSAGES` | Maximum recent chat messages included by the agent configuration. | `10` |
| `LOG_LEVEL` | Logging verbosity, such as `INFO`, `WARNING`, or `ERROR`. | `INFO` |

## Compose networking and local development

The example `.env` is intended for Docker Compose:

- PostgreSQL, MCP, FastAPI, and Streamlit use Compose service names (`db`, `mcp`, `api`) for internal connections.
- Streamlit calls FastAPI at `http://api:8001` inside the Compose network.
- Compose publishes Streamlit on port 8501, FastAPI on host loopback port 8081, and PostgreSQL on host loopback port 5433. MCP remains private to Compose.
- Do not add public AWS security-group rules for database, MCP, or FastAPI ports. The [AWS guide](free-deployment.md) binds Streamlit to host loopback when placing it behind Nginx.

For native local development, use `localhost` instead of the Compose service names in database URLs and set `MCP_SERVER_URL=http://localhost:8000/mcp`. Set `CHAT_API_URL` for the Streamlit process to `http://localhost:8001` if overriding its default. The actual local process ports are MCP 8000, FastAPI 8001, and Streamlit 8501.
