from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app

from .conftest import make_settings


def make_client(**overrides: object) -> TestClient:
    return TestClient(create_app(make_settings(**overrides)))


def test_health_without_database_reports_not_configured() -> None:
    with make_client() as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert body["database"] == "not_configured"


def test_health_with_unreachable_database_reports_error() -> None:
    # Port 1 on localhost refuses connections immediately.
    with make_client(database_url="postgresql://user:pw@127.0.0.1:1/db") as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["database"] == "error"


def test_cors_allows_configured_frontend_origin() -> None:
    with make_client(cors_origins="http://localhost:3000") as client:
        response = client.get("/health", headers={"Origin": "http://localhost:3000"})

    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"


def test_supabase_style_url_is_given_async_driver() -> None:
    settings = Settings(_env_file=None, database_url="postgresql://u:p@db.example.supabase.co:5432/postgres")
    assert settings.database_url.startswith("postgresql+asyncpg://")


def test_supabase_url_reduced_to_project_origin() -> None:
    for pasted in ("https://abcd.supabase.co", "https://abcd.supabase.co/", "https://abcd.supabase.co/rest/v1/"):
        settings = Settings(_env_file=None, supabase_url=pasted)
        assert settings.supabase_issuer == "https://abcd.supabase.co/auth/v1"
