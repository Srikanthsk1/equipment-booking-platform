"""Create and reuse the async PostgreSQL checkpoint pool."""

import asyncio
import os

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from equipment_assistant.config import get_settings

checkpoint_pool: AsyncConnectionPool | None = None
pool_lock: asyncio.Lock | None = None


async def get_checkpoint_pool() -> AsyncConnectionPool:
    """Create or return the shared asynchronous PostgreSQL checkpoint pool.

    Opens the pool the first time it is requested and reuses it for later
    LangGraph checkpoint operations. A lock prevents concurrent first-time
    requests from creating multiple pools.

    Returns:
        An open psycopg connection pool configured for checkpoint storage.
    """
    global checkpoint_pool, pool_lock
    os.environ.setdefault("LANGGRAPH_STRICT_MSGPACK", "true")
    if pool_lock is None:
        pool_lock = asyncio.Lock()
    async with pool_lock:
        if checkpoint_pool is None:
            settings = get_settings()
            checkpoint_pool = AsyncConnectionPool(
                settings.checkpoint_database_url,
                min_size=1,
                max_size=10,
                kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
                open=False,
            )
            await checkpoint_pool.open()
        return checkpoint_pool
