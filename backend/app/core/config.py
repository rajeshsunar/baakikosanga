"""Application settings, loaded from environment variables (and backend/.env locally).

Secrets live only here — in the backend environment — never in frontend code.
"""

from functools import lru_cache
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

APP_VERSION = "0.1.0"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"

    # Postgres connection string from Supabase (Project Settings → Database).
    # Empty means "not configured yet"; the API still starts.
    database_url: str = ""

    # Supabase project URL (Project Settings → API), e.g. https://abcd.supabase.co.
    # Used to verify login tokens against the project's public signing keys.
    supabase_url: str = ""

    # Only for projects still on the legacy shared-secret (HS256) JWT signing.
    # New projects use asymmetric keys and should leave this empty.
    supabase_jwt_secret: str = ""

    # Windows only: folder holding Pango's DLLs for bill PDFs (WeasyPrint),
    # e.g. C:\msys64\ucrt64\bin. Linux/Docker finds Pango by itself.
    weasyprint_dll_directories: str = ""

    # AI assistant (Phase 6). Any provider with an OpenAI-compatible chat API
    # and tool calling — free tiers included (Gemini, Groq, OpenRouter, a local
    # Ollama). Empty key or model → the assistant reports "not set up"; the rest of the
    # app is unaffected. The key lives only here, never in the frontend.
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_api_key: str = ""
    # The provider's model id — pick a free-tier model that supports tool
    # calling (Gemini: listed in AI Studio; Groq: console → Models).
    llm_model: str = ""
    llm_timeout_seconds: float = 30
    # Messages per business per Nepal day (Q19) — also the cost/quota ceiling.
    assistant_daily_limit: int = 200
    # Voice (Phase 7): speech goes to the same provider and key. Empty → use
    # LLM_MODEL (Gemini models take audio). Audio is never stored.
    stt_model: str = ""
    voice_max_seconds: int = 30

    # Comma-separated list of frontend origins allowed to call the API.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    @field_validator("supabase_url")
    @classmethod
    def project_origin_only(cls, value: str) -> str:
        # Keep just https://<ref>.supabase.co — people often paste the REST
        # endpoint (…/rest/v1/) instead, which would make every token's issuer
        # check fail.
        parts = urlsplit(value.strip())
        return f"{parts.scheme}://{parts.netloc}" if parts.scheme and parts.netloc else value.strip()

    @property
    def supabase_issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    @field_validator("database_url")
    @classmethod
    def use_async_driver(cls, value: str) -> str:
        # Supabase hands out postgres:// or postgresql:// URLs; SQLAlchemy's
        # async engine needs the asyncpg driver named explicitly.
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+asyncpg://" + value[len(prefix) :]
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
