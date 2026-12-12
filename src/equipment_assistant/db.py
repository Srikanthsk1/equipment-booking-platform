"""SQLAlchemy base model and transaction-scoped database sessions."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from equipment_assistant.config import get_settings


class Base(DeclarativeBase):
    """Declarative base shared by all persisted application models."""

    pass


@lru_cache
def get_mcp_session_factory() -> sessionmaker[Session]:
    """Return the cached session factory for MCP database operations."""
    engine = create_engine(
        get_settings().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5
    )
    return sessionmaker(bind=engine, expire_on_commit=False)


@lru_cache
def get_app_session_factory() -> sessionmaker[Session]:
    """Return the cached session factory for app and checkpoint metadata."""
    engine = create_engine(
        get_settings().app_database_url, pool_pre_ping=True, pool_size=5, max_overflow=5
    )
    return sessionmaker(bind=engine, expire_on_commit=False)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """Commit a database session or roll it back when work fails."""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def mcp_session_scope() -> Iterator[Session]:
    """Yield a transaction-scoped session for MCP operations."""
    with session_scope(get_mcp_session_factory()) as session:
        yield session


@contextmanager
def app_session_scope() -> Iterator[Session]:
    """Yield a transaction-scoped session for app metadata operations."""
    with session_scope(get_app_session_factory()) as session:
        yield session

