"""Shared helpers for integration tests against a REAL Supabase project.

Runs only when these are set (use a DEVELOPMENT project — it creates and
deletes test accounts):

    DATABASE_URL, SUPABASE_URL           (backend/.env)
    SUPABASE_ANON_KEY                     (Project Settings → API)
    SUPABASE_SERVICE_ROLE_KEY             (Project Settings → API — test-only, never in the frontend)
"""

import asyncio
import json
import urllib.request
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

import asyncpg
import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.core.config import get_settings
from app.main import create_app


class _TestKeys(BaseSettings):
    """Test-only keys, read from the environment or backend/.env. Deliberately
    NOT part of app Settings: the app itself must never hold the service key."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    supabase_anon_key: str = ""
    supabase_service_role_key: str = ""


settings = get_settings()
_keys = _TestKeys()
ANON_KEY = _keys.supabase_anon_key
SERVICE_KEY = _keys.supabase_service_role_key

requires_supabase = pytest.mark.skipif(
    not (settings.database_url and settings.supabase_url and ANON_KEY and SERVICE_KEY),
    reason="needs DATABASE_URL, SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY",
)

PASSWORD = "Test-password-1234!"


def _supabase(method: str, path: str, key: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    request = urllib.request.Request(
        f"{settings.supabase_url}{path}",
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        raw = response.read()
    return json.loads(raw) if raw else {}


@dataclass
class SupabaseUser:
    id: uuid.UUID
    email: str
    token: str
    claims: dict[str, Any]

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


def fresh_email(label: str) -> str:
    return f"baaki-test-{label}-{uuid.uuid4().hex[:8]}@example.com"


def delete_user(user: SupabaseUser) -> None:
    _supabase("DELETE", f"/auth/v1/admin/users/{user.id}", SERVICE_KEY)


def _create_user(label: str, email: str | None = None) -> SupabaseUser:
    email = email or fresh_email(label)
    created = _supabase(
        "POST", "/auth/v1/admin/users", SERVICE_KEY, {"email": email, "password": PASSWORD, "email_confirm": True}
    )
    session = _supabase(
        "POST", "/auth/v1/token?grant_type=password", ANON_KEY, {"email": email, "password": PASSWORD}
    )
    return SupabaseUser(
        id=uuid.UUID(created["id"]),
        email=email,
        token=session["access_token"],
        claims=jwt.decode(session["access_token"], options={"verify_signature": False}),
    )


def _raw_dsn() -> str:
    return settings.database_url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def _as_user(user: SupabaseUser | None, sql: str, *args: Any) -> list[asyncpg.Record]:
    """Run SQL directly in Postgres as `authenticated` with this user's claims
    (or as `anon` when user is None) — bypassing our API entirely."""
    connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
    try:
        async with connection.transaction():
            if user is None:
                await connection.execute("set local role anon")
            else:
                await connection.execute("select set_config('request.jwt.claims', $1, true)", json.dumps(user.claims))
                await connection.execute("set local role authenticated")
            return await connection.fetch(sql, *args)
    finally:
        await connection.close()


def as_user(user: SupabaseUser | None, sql: str, *args: Any) -> list[asyncpg.Record]:
    return asyncio.run(_as_user(user, sql, *args))


@pytest.fixture(scope="module")
def users() -> Iterator[dict[str, SupabaseUser]]:
    created = {label: _create_user(label) for label in ("owner_a", "owner_b", "staff_c")}
    yield created

    async def cleanup() -> None:
        connection = await asyncpg.connect(_raw_dsn(), statement_cache_size=0)
        try:
            ids = [user.id for user in created.values()]
            await connection.execute("delete from public.businesses where created_by = any($1::uuid[])", ids)
        finally:
            await connection.close()

    try:
        asyncio.run(cleanup())
    finally:
        # Always remove the test accounts, even if business cleanup failed.
        for user in created.values():
            _supabase("DELETE", f"/auth/v1/admin/users/{user.id}", SERVICE_KEY)


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def businesses(client: TestClient, users: dict[str, SupabaseUser]) -> dict[str, str]:
    ids = {}
    for label, name in (("owner_a", "A Kirana Pasal"), ("owner_b", "B Grocery")):
        response = client.post("/businesses", json={"name": name, "phone": "9800000000"}, headers=users[label].headers)
        assert response.status_code == 201, response.text
        ids[label] = response.json()["id"]
    return ids
