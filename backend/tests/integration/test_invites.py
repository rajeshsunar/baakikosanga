"""Staff invites (migration 0008): an owner adds an email that has no account
yet; that person becomes staff on their first sign-in."""

from fastapi.testclient import TestClient

from tests.integration.support import (
    SupabaseUser,
    _create_user,
    as_user,
    delete_user,
    requires_supabase,
    fresh_email,
)

pytestmark = requires_supabase


def test_invite_then_join_on_first_sign_in(
    client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]
) -> None:
    owner = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    email = fresh_email("invited")

    invited = client.post(f"{url}/members", json={"email": email.upper()}, headers=owner.headers)
    assert invited.status_code == 201, invited.text
    body = invited.json()
    assert body["status"] == "invited" and body["email"] == email
    # Adding the same email again keeps one invite.
    assert client.post(f"{url}/members", json={"email": email}, headers=owner.headers).json()["id"] == body["id"]

    listed = client.get(f"{url}/invites", headers=owner.headers)
    assert [invite["email"] for invite in listed.json()] == [email]
    # Only the owner of this business sees its invites.
    assert client.get(f"{url}/invites", headers=users["owner_b"].headers).status_code == 404
    assert as_user(users["owner_b"], "select * from public.staff_invites") == []

    newcomer = _create_user("invited", email)
    try:
        me = client.get("/me", headers=newcomer.headers).json()
        assert me["membership"]["role"] == "staff"
        assert me["membership"]["business"]["id"] == businesses["owner_a"]
        assert client.get(f"{url}/invites", headers=owner.headers).json() == []
        members = client.get(f"{url}/members", headers=owner.headers).json()
        assert any(member["email"] == email and member["role"] == "staff" for member in members)
        # Joining is recorded.
        entries = as_user(
            owner, "select action from public.audit_log where business_id = $1 and actor_user_id = $2",
            businesses["owner_a"], newcomer.id,
        )
        assert [entry["action"] for entry in entries] == ["join_by_invite"]
    finally:
        delete_user(newcomer)


def test_owner_cancels_invite(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    owner = users["owner_a"]
    url = f"/businesses/{businesses['owner_a']}"
    invite = client.post(f"{url}/members", json={"email": fresh_email("cancel")}, headers=owner.headers).json()

    # Other people can't cancel it.
    assert client.delete(f"{url}/invites/{invite['id']}", headers=users["owner_b"].headers).status_code == 404

    assert client.delete(f"{url}/invites/{invite['id']}", headers=owner.headers).status_code == 204
    assert all(row["id"] != invite["id"] for row in client.get(f"{url}/invites", headers=owner.headers).json())
    assert client.delete(f"{url}/invites/{invite['id']}", headers=owner.headers).status_code == 404


def test_business_needs_ten_digit_phone(client: TestClient, users: dict[str, SupabaseUser], businesses: dict[str, str]) -> None:
    url = f"/businesses/{businesses['owner_a']}"
    owner = users["owner_a"]
    assert client.patch(url, json={"phone": "98000"}, headers=owner.headers).status_code == 422
    assert client.patch(url, json={"phone": None}, headers=owner.headers).status_code == 422
    assert client.patch(url, json={"phone": "9841-000-000"}, headers=owner.headers).json()["phone"] == "9841000000"
