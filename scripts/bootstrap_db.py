"""Run application schema migrations and initialize LangGraph's checkpoint tables."""

import asyncio
import logging
import os

from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
import psycopg
from psycopg import sql
from sqlalchemy import create_engine, text

from equipment_assistant.config import get_settings
from equipment_assistant.logging_config import configure_logging

logger = logging.getLogger(__name__)


async def setup_checkpointer() -> None:
    """Create the LangGraph checkpoint tables in the configured database."""
    settings = get_settings()
    async with AsyncPostgresSaver.from_conn_string(settings.migration_database_url.replace(
        "postgresql+psycopg://", "postgresql://", 1
    )) as saver:
        await saver.setup()


def create_runtime_roles() -> None:
    """Create or refresh the restricted MCP and application database roles."""
    settings = get_settings()
    roles = [
        (settings.mcp_db_user, settings.mcp_db_password),
        (settings.app_db_user, settings.app_db_password),
    ]
    if any(not password for _, password in roles):
        raise RuntimeError("MCP_DB_PASSWORD and APP_DB_PASSWORD must be configured.")
    admin_url = settings.migration_database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(admin_url, autocommit=True) as connection:
        for role, password in roles:
            role_exists = connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)
            ).fetchone()
            if role_exists is None:
                connection.execute(sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                ))
            else:
                connection.execute(sql.SQL("ALTER ROLE {} WITH LOGIN PASSWORD {}").format(
                    sql.Identifier(role), sql.Literal(password)
                ))
            logger.info(
                "Runtime database role ensured",
                extra={"event": "database.role.ready", "database_role": role},
            )


def grant_runtime_privileges() -> None:
    """Grant each runtime role only the privileges required by its service."""
    settings = get_settings()
    engine = create_engine(settings.migration_database_url)
    quote = engine.dialect.identifier_preparer.quote
    with engine.begin() as connection:
        mcp_role, app_role = quote(settings.mcp_db_user), quote(settings.app_db_user)
        connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {mcp_role}, {app_role}"))
        connection.execute(text(f"GRANT SELECT ON equipment TO {mcp_role}"))
        connection.execute(text(f"GRANT SELECT, INSERT, UPDATE ON reservations TO {mcp_role}"))
        connection.execute(text(
            f"GRANT SELECT, INSERT, UPDATE, DELETE ON conversation_threads TO {app_role}"
        ))
        result = connection.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' "
            "AND tablename IN ('checkpoints', 'checkpoint_blobs', 'checkpoint_writes', "
            "'checkpoint_migrations')"
        ))
        for (table_name,) in result:
            connection.execute(text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE ON {quote(table_name)} TO {app_role}"
            ))
    engine.dispose()


def main() -> None:
    """Initialize database roles, schema, checkpoint tables, and grants."""
    configure_logging("database-bootstrap")
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    logger.info("Database bootstrap started", extra={"event": "database.bootstrap.started"})
    create_runtime_roles()
    alembic_config = Config("alembic.ini")
    alembic_config.attributes["configure_logger"] = False
    command.upgrade(alembic_config, "head")
    logger.info("Alembic migrations applied", extra={"event": "database.migrations.applied"})
    asyncio.run(setup_checkpointer())
    logger.info(
        "LangGraph checkpoint schema initialized",
        extra={"event": "database.checkpoint_schema.ready"},
    )
    grant_runtime_privileges()
    logger.info("Database bootstrap completed", extra={"event": "database.bootstrap.completed"})


if __name__ == "__main__":
    main()

