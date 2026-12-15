"""Phase 2 exit criteria against a REAL Supabase project.

Proves that two businesses cannot read or write each other's data — through
the API *and* directly in Postgres under each user's identity — and that
staff permissions hold. Setup: tests/integration/support.py.

    .venv/Scripts/python -m pytest tests/integration -v
"""

import uuid
from typing import Any

import asyncpg
import pytest
from fastapi.testclient import TestClient

from tests.integration.support import SupabaseUser, as_user, requires_supabase

pytestmark = requires_supabase


# ── sign-up & onboarding ────────────────────────────────────────────


def test_profile_created_on_signup(client: TestClient, users: dict[str, SupabaseUser]) -> None:
    response = client.get("/me", headers=users["staff_c"].headers)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == users["staff_c"].email
    assert body["membership"] is None


def test_owner_sees_own_business(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    body = client.get("/me", headers=users["owner_a"].headers).json()
    assert body["membership"]["role"] == "owner"
    assert body["membership"]["business"]["id"] == businesses["owner_a"]


def test_one_business_per_user(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    response = client.post("/businesses", json={"name": "Second shop", "phone": "9800000001"}, headers=users["owner_a"].headers)
    assert response.status_code == 409


# ── isolation through the API ───────────────────────────────────────


@pytest.mark.parametrize(
    ("method", "suffix", "body"),
    [
        ("GET", "", None),
        ("PATCH", "", {"name": "Hijacked"}),
        ("GET", "/members", None),
        ("POST", "/members", {"email": "x@example.com"}),
    ],
)
def test_api_blocks_other_business(
    client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str], method: str, suffix: str, body: Any
) -> None:
    response = client.request(
        method, f"/businesses/{businesses['owner_b']}{suffix}", json=body, headers=users["owner_a"].headers
    )
    assert response.status_code == 404, "A must not even learn that B's business exists"
    unchanged = client.get(f"/businesses/{businesses['owner_b']}", headers=users["owner_b"].headers).json()
    assert unchanged["name"] == "B Grocery"


# ── isolation directly in Postgres (RLS) ────────────────────────────


def test_rls_hides_other_business_rows(users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    visible = as_user(users["owner_a"], "select id::text from public.businesses")
    assert [row["id"] for row in visible] == [businesses["owner_a"]]

    members = as_user(users["owner_a"], "select business_id::text from public.business_members")
    assert {row["business_id"] for row in members} == {businesses["owner_a"]}

    others = as_user(users["owner_a"], "select id from public.users where id = $1", users["owner_b"].id)
    assert others == []


def test_rls_blocks_direct_writes(users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    updated = as_user(
        users["owner_a"], "update public.businesses set name = 'Hijacked' where id = $1 returning id", uuid.UUID(businesses["owner_b"])
    )
    assert updated == []

    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(
            users["owner_a"],
            "insert into public.business_members (business_id, user_id, role) values ($1, $2, 'owner')",
            uuid.UUID(businesses["owner_b"]),
            users["owner_a"].id,
        )

    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(users["owner_a"], "update public.businesses set created_by = $1", users["owner_b"].id)


def test_anon_sees_nothing(businesses: dict[str, str]) -> None:
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(None, "select * from public.businesses")


# ── staff permissions ───────────────────────────────────────────────


def test_staff_lifecycle(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    a, staff = users["owner_a"], users["staff_c"]
    business_url = f"/businesses/{businesses['owner_a']}"

    # Owner of another business can't be added as staff.
    assert client.post(f"{business_url}/members", json={"email": users["owner_b"].email}, headers=a.headers).status_code == 409
    # An email with no account yet becomes an invite (tests/integration/test_invites.py).
    invited = client.post(f"{business_url}/members", json={"email": "nobody@example.com"}, headers=a.headers)
    assert invited.status_code == 201 and invited.json()["status"] == "invited"

    added = client.post(f"{business_url}/members", json={"email": staff.email}, headers=a.headers)
    assert added.status_code == 201, added.text
    assert added.json()["role"] == "staff"

    # Staff can read the business but not change it or manage members.
    assert client.get(business_url, headers=staff.headers).status_code == 200
    assert client.patch(business_url, json={"name": "Staff edit"}, headers=staff.headers).status_code == 403
    assert client.post(f"{business_url}/members", json={"email": users["owner_b"].email}, headers=staff.headers).status_code == 403
    assert client.patch(f"{business_url}/members/{a.id}", json={"is_active": False}, headers=staff.headers).status_code == 403

    # Owner can't deactivate themselves.
    assert client.patch(f"{business_url}/members/{a.id}", json={"is_active": False}, headers=a.headers).status_code == 409

    # Deactivated staff lose access immediately.
    removed = client.patch(f"{business_url}/members/{staff.id}", json={"is_active": False}, headers=a.headers)
    assert removed.status_code == 200 and removed.json()["is_active"] is False
    assert client.get(business_url, headers=staff.headers).status_code == 404


def test_owner_update_is_audited(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    a = users["owner_a"]
    response = client.patch(f"/businesses/{businesses['owner_a']}", json={"pan_number": "123456789"}, headers=a.headers)
    assert response.status_code == 200 and response.json()["pan_number"] == "123456789"

    entries = as_user(
        a,
        "select action, before->>'pan_number' as old_pan, after->>'pan_number' as new_pan "
        "from public.audit_log where business_id = $1 and action = 'update'",
        uuid.UUID(businesses["owner_a"]),
    )
    assert [(row["old_pan"], row["new_pan"]) for row in entries] == [(None, "123456789")]

    # Audit trail is append-only for app users.
    with pytest.raises(asyncpg.InsufficientPrivilegeError):
        as_user(a, "delete from public.audit_log where business_id = $1", uuid.UUID(businesses["owner_a"]))
