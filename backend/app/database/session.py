"""Async SQLAlchemy engine and session factory."""

import logging

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.schemas.health import DatabaseStatus

logger = logging.getLogger(__name__)


class Base(DeclarativeBase):
    """Base class for all ORM models (added from Phase 2 onwards)."""


def create_engine(database_url: str) -> AsyncEngine | None:
    if not database_url:
        return None
    return create_async_engine(
        database_url,
        pool_pre_ping=True,
        # Fail fast instead of hanging if the database or pooler stalls:
        # wait at most 10 s for a free pooled connection, recycle
        # connections every 30 min, and bound connect / query time.
        pool_timeout=10,
        pool_recycle=1800,
        connect_args={
            # Supabase's connection pooler does not support prepared
            # statements; disabling the cache keeps both the pooler and
            # direct connections working.
            "statement_cache_size": 0,
            "timeout": 10,  # seconds to establish a connection
            "command_timeout": 30,  # seconds per statement
        },
    )


def create_session_factory(engine: AsyncEngine | None) -> async_sessionmaker[AsyncSession] | None:
    if engine is None:
        return None
    return async_sessionmaker(engine, expire_on_commit=False)


async def check_database(engine: AsyncEngine | None) -> DatabaseStatus:
    if engine is None:
        return "not_configured"
    try:
        async with engine.connect() as connection:
            await connection.execute(text("select 1"))
    except Exception:
        logger.exception("Database health check failed")
        return "error"
    return "ok"
