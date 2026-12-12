import pytest

# Real-project fixtures (module-scoped: each test module gets fresh accounts).
from tests.integration.support import businesses, client, users  # noqa: F401


@pytest.fixture(autouse=True)
def fake_jwks() -> None:
    """Override the root conftest's fake key: integration tests must verify
    real tokens against the project's real JWKS."""
