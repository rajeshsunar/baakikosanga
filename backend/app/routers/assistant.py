"""The AI assistant (Phase 6, text). Optional: every action it can take is
also on the app's ordinary screens.

POST /assistant/messages                 — send a message, get a reply
GET  /assistant/status                   — set up? messages left today?
POST /assistant/actions/{id}/confirm     — save a prepared record (exactly as previewed)
POST /assistant/actions/{id}/cancel      — discard it
"""

import uuid

from fastapi import APIRouter, Request

from app.ai.llm import LLMClient, LLMNotConfigured, client_from_settings
from app.core.security import CurrentUser
from app.database.dependencies import UserDB, session_factory
from app.schemas.assistant import AssistantMessageIn, AssistantReply, AssistantStatus, PendingActionOut
from app.services import assistant

router = APIRouter(prefix="/businesses/{business_id}/assistant", tags=["assistant"])


def _llm_factory(request: Request):  # type: ignore[no-untyped-def]
    """Tests replace app.state.llm_factory with a scripted model."""
    custom = getattr(request.app.state, "llm_factory", None)
    if custom is not None:
        return custom
    settings = request.app.state.settings
    return lambda: client_from_settings(settings)


def _configured(request: Request) -> bool:
    try:
        client: LLMClient = _llm_factory(request)()
    except LLMNotConfigured:
        return False
    return client is not None


@router.get("/status", response_model=AssistantStatus)
async def read_status(business_id: uuid.UUID, request: Request, user: CurrentUser, db: UserDB) -> AssistantStatus:
    return await assistant.get_status(
        db, user, business_id, _configured(request), request.app.state.settings.assistant_daily_limit
    )


@router.post("/messages", response_model=AssistantReply)
async def send_message(
    business_id: uuid.UUID, data: AssistantMessageIn, request: Request, user: CurrentUser
) -> AssistantReply:
    # No request-wide database session here: the service opens short ones
    # between model calls, so no connection waits on the provider.
    return await assistant.send_message(
        session_factory(request),
        _llm_factory(request),
        request.app.state.settings.assistant_daily_limit,
        user,
        business_id,
        data,
    )


@router.post("/actions/{action_id}/confirm", response_model=PendingActionOut)
async def confirm_action(
    business_id: uuid.UUID, action_id: uuid.UUID, user: CurrentUser, db: UserDB
) -> PendingActionOut:
    """Records exactly what was previewed. Repeating it returns the same result."""
    return await assistant.confirm_action(db, user, business_id, action_id)


@router.post("/actions/{action_id}/cancel", response_model=PendingActionOut)
async def cancel_action(
    business_id: uuid.UUID, action_id: uuid.UUID, user: CurrentUser, db: UserDB
) -> PendingActionOut:
    return await assistant.cancel_action(db, user, business_id, action_id)
