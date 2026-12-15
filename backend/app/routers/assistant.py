"""The AI assistant (Phase 6, text). Optional: every action it can take is
also on the app's ordinary screens.

POST /assistant/messages                 — send a message, get a reply
GET  /assistant/status                   — set up? messages left today?
POST /assistant/actions/{id}/confirm     — save a prepared record (exactly as previewed)
POST /assistant/actions/{id}/cancel      — discard it
POST /assistant/transcribe               — voice (Phase 7): WAV recording in, transcript out
"""

import uuid

from fastapi import APIRouter, HTTPException, Request, status

from app.ai.llm import LLMClient, LLMNotConfigured, client_from_settings
from app.ai.stt import transcriber_from_settings
from app.core.ratelimit import RateLimiter
from app.core.security import CurrentUser
from app.database.dependencies import UserDB, session_factory
from app.schemas.assistant import AssistantMessageIn, AssistantReply, AssistantStatus, PendingActionOut, TranscriptOut
from app.services import assistant

router = APIRouter(prefix="/businesses/{business_id}/assistant", tags=["assistant"])

# Per user, across their businesses: a person types or speaks a few messages a
# minute at most; more is a stuck client or a script.
_per_minute = RateLimiter(limit=15, window_seconds=60)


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
    _per_minute.check(str(user.id))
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


def _transcriber_factory(request: Request):  # type: ignore[no-untyped-def]
    """Tests replace app.state.transcriber_factory with a scripted one."""
    custom = getattr(request.app.state, "transcriber_factory", None)
    if custom is not None:
        return custom
    settings = request.app.state.settings
    return lambda: transcriber_from_settings(settings)


async def _read_audio(request: Request, limit: int) -> bytes:
    if request.headers.get("content-type", "").split(";")[0].strip() not in ("audio/wav", "audio/x-wav", "audio/wave"):
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, {"code": "audio_not_wav", "message": "Send the recording as audio/wav"}
        )
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, {"code": "audio_too_long", "message": "The recording is too long"}
        )
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > limit:
            raise HTTPException(
                status.HTTP_413_CONTENT_TOO_LARGE, {"code": "audio_too_long", "message": "The recording is too long"}
            )
    return bytes(body)


@router.post("/transcribe", response_model=TranscriptOut)
async def transcribe(business_id: uuid.UUID, request: Request, user: CurrentUser) -> TranscriptOut:
    """Body: the recording as audio/wav (16-bit mono PCM). Nothing is stored."""
    _per_minute.check(str(user.id))
    settings = request.app.state.settings
    # 48 kHz is the most the format check accepts; a second of slack.
    audio = await _read_audio(request, 44 + 48000 * 2 * (settings.voice_max_seconds + 1))
    return await assistant.transcribe(
        session_factory(request),
        _transcriber_factory(request),
        settings.assistant_daily_limit,
        settings.voice_max_seconds,
        user,
        business_id,
        audio,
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
