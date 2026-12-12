"""Login-token verification (app/core/security.py)."""

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.security import TokenVerifier
from app.main import create_app

from .conftest import ISSUER, MakeToken, make_settings


def verifier(**overrides: object) -> TokenVerifier:
    return TokenVerifier(make_settings(**overrides))


def test_valid_token_is_accepted(make_token: MakeToken) -> None:
    claims = verifier().verify(make_token(sub="11111111-1111-1111-1111-111111111111"))
    assert claims["sub"] == "11111111-1111-1111-1111-111111111111"


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"exp": 1}, "expired"),
        ({"aud": "something-else"}, "wrong audience"),
        ({"iss": "https://other-project.supabase.co/auth/v1"}, "token from another Supabase project"),
        ({"role": "anon"}, "anon key, not a signed-in user"),
        ({"role": "service_role"}, "service-role key"),
        ({"sub": None}, "no subject"),
    ],
)
def test_bad_claims_are_rejected(make_token: MakeToken, overrides: dict, reason: str) -> None:
    with pytest.raises(jwt.InvalidTokenError):
        verifier().verify(make_token(**overrides))


def test_token_signed_by_unknown_key_is_rejected(make_token: MakeToken) -> None:
    forged = make_token(key=ec.generate_private_key(ec.SECP256R1()))
    with pytest.raises(jwt.InvalidSignatureError):
        verifier().verify(forged)


def test_hs256_rejected_unless_legacy_secret_configured(make_token: MakeToken) -> None:
    secret = "legacy-secret-that-is-at-least-32-bytes-long"
    token = make_token(key=secret, algorithm="HS256")

    with pytest.raises(jwt.InvalidTokenError):
        verifier().verify(token)
    assert verifier(supabase_jwt_secret=secret).verify(token)["iss"] == ISSUER


def test_unsigned_token_is_rejected(client: TestClient) -> None:
    unsigned = jwt.encode({"sub": "x", "role": "authenticated"}, None, algorithm="none")
    with pytest.raises(jwt.PyJWTError):
        verifier().verify(unsigned)
    assert client.get("/me", headers={"Authorization": f"Bearer {unsigned}"}).status_code == 401


def test_verification_refused_when_auth_not_configured(make_token: MakeToken) -> None:
    with pytest.raises(jwt.InvalidTokenError):
        TokenVerifier(make_settings(supabase_url="")).verify(make_token())


# ── through the API ─────────────────────────────────────────────────


def test_protected_endpoint_requires_token(client: TestClient) -> None:
    response = client.get("/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_protected_endpoint_rejects_invalid_token(client: TestClient, make_token: MakeToken) -> None:
    response = client.get("/me", headers={"Authorization": f"Bearer {make_token(exp=1)}"})
    assert response.status_code == 401


def test_valid_token_reaches_database_layer(client: TestClient, make_token: MakeToken) -> None:
    # No DATABASE_URL in tests: auth passes, then the DB dependency reports 503.
    response = client.get("/me", headers={"Authorization": f"Bearer {make_token()}"})
    assert response.status_code == 503


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/me"),
        ("patch", "/me"),
        ("post", "/businesses"),
        ("get", "/businesses/00000000-0000-0000-0000-000000000000"),
        ("patch", "/businesses/00000000-0000-0000-0000-000000000000"),
        ("get", "/businesses/00000000-0000-0000-0000-000000000000/members"),
        ("post", "/businesses/00000000-0000-0000-0000-000000000000/members"),
        ("patch", "/businesses/00000000-0000-0000-0000-000000000000/members/00000000-0000-0000-0000-000000000000"),
    ],
)
def test_every_business_endpoint_is_protected(method: str, path: str) -> None:
    with TestClient(create_app(make_settings())) as client:
        response = client.request(method.upper(), path, json={})
    assert response.status_code == 401, f"{method.upper()} {path} must require sign-in"
