"""FastAPI entry point — a modular monolith (docs/00-architecture.md).

Run locally:  uvicorn app.main:app --reload
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import APP_VERSION, Settings, get_settings
from app.core.security import TokenVerifier
from app.database.session import create_engine, create_session_factory
from app.routers import assistant, bills, bookkeeping, businesses, credit, health, inventory, me


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_engine(settings.database_url)
        app.state.engine = engine
        app.state.session_factory = create_session_factory(engine)
        yield
        if engine is not None:
            await engine.dispose()

    app = FastAPI(
        title="Baaki Ko Sanga API",
        version=APP_VERSION,
        lifespan=lifespan,
        # Interactive docs are handy for Postman-style testing in development only.
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url=None,
    )
    app.state.settings = settings
    app.state.token_verifier = TokenVerifier(settings)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health.router)
    app.include_router(me.router)
    app.include_router(businesses.router)
    app.include_router(inventory.router)
    app.include_router(bookkeeping.router)
    app.include_router(bills.router)
    app.include_router(credit.router)
    app.include_router(assistant.router)
    return app


app = create_app()
