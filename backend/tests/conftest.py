"""Shared test fixtures: a fake Supabase project with real signing keys."""

import json
import time
import uuid
from collections.abc import Callable
from typing import Any

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

SUPABASE_URL = "https://test-project.supabase.co"
ISSUER = f"{SUPABASE_URL}/auth/v1"
KID = "test-key-1"


@pytest.fixture(scope="session")
def signing_key() -> ec.EllipticCurvePrivateKey:
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture(autouse=True)
def fake_jwks(monkeypatch: pytest.MonkeyPatch, signing_key: ec.EllipticCurvePrivateKey) -> None:
    """Serve our test public key wherever PyJWKClient would fetch the JWKS."""
    public_jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(signing_key.public_key()))
    public_jwk.update(kid=KID, alg="ES256", use="sig")
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda self: {"keys": [public_jwk]})


MakeToken = Callable[..., str]


@pytest.fixture
def make_token(signing_key: ec.EllipticCurvePrivateKey) -> MakeToken:
    def _make(*, key: Any = None, algorithm: str = "ES256", headers: dict[str, Any] | None = None, **overrides: Any) -> str:
        now = int(time.time())
        claims = {
            "sub": str(uuid.uuid4()),
            "email": "ram@example.com",
            "role": "authenticated",
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now,
            "exp": now + 3600,
        } | overrides
        claims = {k: v for k, v in claims.items() if v is not None}
        return jwt.encode(
            claims,
            key if key is not None else signing_key,
            algorithm=algorithm,
            headers={"kid": KID} | (headers or {}),
        )

    return _make


def make_settings(**overrides: Any) -> Settings:
    # _env_file=None: tests must not depend on a developer's local .env
    return Settings(_env_file=None, **({"app_env": "test", "supabase_url": SUPABASE_URL} | overrides))


@pytest.fixture
def client() -> TestClient:
    with TestClient(create_app(make_settings())) as test_client:
        yield test_client
