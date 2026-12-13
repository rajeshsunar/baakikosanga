"""Per-request database session that runs as the signed-in user.

Each request gets one transaction in which we:
  1. `set local role authenticated` — drop the connection's privileges to the
     same role Supabase uses for signed-in users, which does NOT bypass RLS;
  2. set `request.jwt.claims` to the *verified* token claims, so Postgres'
     auth.uid() returns this user.

Row Level Security therefore applies to every backend query — a second wall
behind the business_id checks in the services. `local` scopes both settings
to this transaction, so a pooled connection never leaks one user's identity
into the next request.
"""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.security import AuthenticatedUser, CurrentUser


def session_factory(request: Request) -> async_sessionmaker[AsyncSession]:
    factory: async_sessionmaker[AsyncSession] | None = request.app.state.session_factory
    if factory is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Database is not configured")
    return factory


@asynccontextmanager
async def user_session(
    factory: async_sessionmaker[AsyncSession], user: AuthenticatedUser
) -> AsyncIterator[AsyncSession]:
    """One short transaction as the signed-in user (commits on success).

    The assistant uses several of these per request so that no connection is
    held while waiting for the language model."""
    async with factory() as session, session.begin():
        await session.execute(
            text("select set_config('request.jwt.claims', :claims, true)"),
            {"claims": json.dumps(user.claims)},
        )
        await session.execute(text("set local role authenticated"))
        yield session


async def get_user_db(request: Request, user: CurrentUser) -> AsyncIterator[AsyncSession]:
    async with user_session(session_factory(request), user) as session:
        yield session


UserDB = Annotated[AsyncSession, Depends(get_user_db)]
