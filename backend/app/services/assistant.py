"""The assistant: one user message in, one reply out (docs/03-ai-assistant.md).

Flow for a message:
  1. Check membership and the daily cap; store the user's message.
  2. Ask the model, with the role's tools. For each tool call: validate the
     arguments, run a read tool (its result goes back to the model and to the
     app as a card) or turn a write tool into a pending proposal.
     At most MAX_ROUNDS rounds.
  3. Guard: every figure in the reply must come from this turn's tool results
     (or the user's own words / today's date); otherwise the reply is replaced.
  4. Store the tool calls and the reply.

Database work happens in short transactions between model calls, so no
connection is held while the provider is thinking.

Confirm executes the stored proposal through the ordinary services, inside
one transaction with the proposal row locked; the proposal's id is the
idempotency key, so a double tap records once.
"""

import json
import logging
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import func, insert, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.ai import tools
from app.ai.llm import LLMClient, LLMError, LLMNotConfigured, LLMRateLimited, ToolCall
from app.ai.stt import BadAudio, Transcriber, check_wav
from app.ai.numbers import unsupported_figures
from app.ai.prompt import system_prompt, today_line
from app.core.errors import http_error_from_db
from app.core.security import AuthenticatedUser
from app.database.dependencies import user_session
from app.models import AssistantConversation, AssistantMessage, Business, PendingAction, User
from app.schemas.assistant import (
    AssistantMessageIn,
    AssistantReply,
    AssistantStatus,
    PendingActionOut,
    TranscriptOut,
)
from app.schemas.identity import Role
from app.services.bookkeeping import nepal_today
from app.services.identity import get_role

logger = logging.getLogger(__name__)

MAX_ROUNDS = 5
CONTEXT_MESSAGES = 12
CONVERSATION_IDLE = timedelta(minutes=30)
MAX_TOOL_RESULT_CHARS = 6000
MAX_PROPOSALS = 10  # records one message may prepare

FALLBACK = {
    "ne": {
        "action": "तल हेर्नुहोस्, ठीक भए \"पक्का गर्नुहोस्\" थिच्नुहोस्।",
        "cards": "विवरण तल छ।",
        "none": "माफ गर्नुहोस्, मैले यसको जवाफ दिन सकिनँ। अलि फरक तरिकाले सोध्नुहोस्।",
    },
    "en": {
        "action": "Please check below, and tap \"Confirm\" if it's right.",
        "cards": "Here are the details.",
        "none": "Sorry, I couldn't answer that. Please try asking another way.",
    },
}


def _error(http_status: int, code: str, message: str) -> HTTPException:
    return HTTPException(http_status, detail={"code": code, "message": message})


def _now() -> datetime:
    return datetime.now(UTC)


# ── status and the daily cap ─────────────────────────────────────────


async def _used_today(db: AsyncSession, business_id: uuid.UUID) -> int:
    """User messages sent today (Nepal time) by everyone in the business."""
    return (
        await db.scalar(text("select public.assistant_messages_today(:business_id)"), {"business_id": business_id})
    ) or 0


async def get_status(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, configured: bool, daily_limit: int
) -> AssistantStatus:
    await get_role(db, user, business_id)
    used = await _used_today(db, business_id)
    return AssistantStatus(
        configured=configured, daily_limit=daily_limit, used_today=used, remaining_today=max(daily_limit - used, 0)
    )


# ── conversation state ───────────────────────────────────────────────


async def _conversation(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, conversation_id: uuid.UUID | None
) -> uuid.UUID:
    if conversation_id is not None:
        found = await db.scalar(
            select(AssistantConversation.id).where(
                AssistantConversation.id == conversation_id,
                AssistantConversation.business_id == business_id,
                AssistantConversation.user_id == user.id,
                AssistantConversation.last_message_at > _now() - CONVERSATION_IDLE,
            )
        )
        if found is not None:
            return found
    return await db.scalar(
        insert(AssistantConversation)
        .values(business_id=business_id, user_id=user.id)
        .returning(AssistantConversation.id)
    )


async def _history(db: AsyncSession, conversation_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(AssistantMessage.role, AssistantMessage.content)
            .where(
                AssistantMessage.conversation_id == conversation_id,
                AssistantMessage.role.in_(("user", "assistant")),
                AssistantMessage.content.is_not(None),
            )
            .order_by(AssistantMessage.seq.desc())
            .limit(CONTEXT_MESSAGES)
        )
    ).all()
    return [{"role": role, "content": content} for role, content in reversed(rows)]


async def _live_actions(db: AsyncSession, conversation_id: uuid.UUID) -> list[PendingAction]:
    return list(
        await db.scalars(
            select(PendingAction)
            .where(
                PendingAction.conversation_id == conversation_id,
                PendingAction.status == "pending",
                PendingAction.expires_at > _now(),
            )
            .order_by(PendingAction.created_at, PendingAction.id)
        )
    )


def _action_out(action: PendingAction) -> PendingActionOut:
    expired = action.status == "pending" and action.expires_at <= _now()
    return PendingActionOut(
        id=action.id,
        tool_name=action.tool_name,
        status="expired" if expired else action.status,  # type: ignore[arg-type]
        preview=action.preview,
        expires_at=action.expires_at,
        result_type=action.result_type,  # type: ignore[arg-type]
        result_id=action.result_id,
    )


# ── running one tool call ────────────────────────────────────────────


def _card(name: str, result: dict[str, Any]) -> dict[str, Any] | None:
    if name == "find_products" and result.get("products"):
        return {"type": "products", "products": result["products"]}
    if name == "list_low_stock":
        return {"type": "products", "low_stock": True, "products": result.get("products", [])}
    if name == "get_summary":
        return {"type": "summary", **result}
    if name == "get_recent_transactions":
        return {"type": "transactions", "transactions": result.get("transactions", [])}
    return None


async def _run_tool(
    factory: async_sessionmaker[AsyncSession],
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    role: Role,
    conversation_id: uuid.UUID,
    call: ToolCall,
    replace_earlier: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None, PendingAction | None, list[uuid.UUID]]:
    """Returns (result for the model, card for the app, new proposal, proposals it replaced).

    The first proposal of a message cancels the unconfirmed ones from earlier
    messages, so a correction ("no, 6") can't leave both versions open; the
    records one message prepares ("400 for snacks and 5000 for the table")
    stay side by side."""
    try:
        args = tools.parse_args(call.name, role, call.arguments)
        async with user_session(factory, user) as db:
            ctx = tools.ToolContext(db, user, business_id, role)
            if call.name in tools.READERS:
                result = await tools.READERS[call.name](ctx, args)
                return result, _card(call.name, result), None, []

            proposal = await tools.PROPOSERS[call.name](ctx, args)
            replaced: list[uuid.UUID] = []
            if replace_earlier:
                replaced = list(
                    await db.scalars(
                        update(PendingAction)
                        .where(PendingAction.conversation_id == conversation_id, PendingAction.status == "pending")
                        .values(status="cancelled", decided_at=func.now())
                        .returning(PendingAction.id)
                    )
                )
            action = await db.scalar(
                insert(PendingAction)
                .values(
                    conversation_id=conversation_id,
                    business_id=business_id,
                    user_id=user.id,
                    tool_name=proposal.tool_name,
                    validated_args=proposal.validated_args,
                    preview=proposal.preview,
                )
                .returning(PendingAction)
            )
            assert action is not None
            return (
                {
                    "status": "prepared_not_saved",
                    "preview": proposal.preview,
                    "next_step": "Prepare any other records the user asked for in this message, then tell the "
                    "user to check the cards and tap Confirm. Nothing is saved until then.",
                },
                None,
                action,
                replaced,
            )
    except tools.ToolFailure as failure:
        return {"error": failure.code, "message": failure.message}, None, None, []
    except HTTPException as exc:
        failure = tools._http_failure(exc)
        return {"error": failure.code, "message": failure.message}, None, None, []


def _tool_message(call: ToolCall, result: dict[str, Any]) -> dict[str, Any]:
    content = json.dumps(result, ensure_ascii=False, default=str)
    if len(content) > MAX_TOOL_RESULT_CHARS:
        content = content[:MAX_TOOL_RESULT_CHARS] + "…(truncated)"
    return {"role": "tool", "tool_call_id": call.id, "name": call.name, "content": content}


# ── one message ──────────────────────────────────────────────────────


async def send_message(
    factory: async_sessionmaker[AsyncSession],
    llm_factory: Callable[[], LLMClient],
    daily_limit: int,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    data: AssistantMessageIn,
) -> AssistantReply:
    started = time.monotonic()
    try:
        llm = llm_factory()
    except LLMNotConfigured:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_not_configured", "The assistant isn't set up yet"
        ) from None

    today = nepal_today()
    async with user_session(factory, user) as db:
        role = await get_role(db, user, business_id)
        used = await _used_today(db, business_id)
        if used >= daily_limit:
            raise _error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "assistant_limit_reached",
                "Today's assistant messages are used up; the buttons still work",
            )
        language = (await db.scalar(select(User.preferred_language).where(User.id == user.id))) or "ne"
        business = (await db.execute(select(Business.name, Business.name_ne).where(Business.id == business_id))).one()
        conversation_id = await _conversation(db, user, business_id, data.conversation_id)
        history = await _history(db, conversation_id)
        live = await _live_actions(db, conversation_id)
        await db.execute(
            insert(AssistantMessage).values(
                conversation_id=conversation_id,
                business_id=business_id,
                user_id=user.id,
                role="user",
                content=data.text,
                input_mode=data.input_mode,
            )
        )
        await db.execute(
            update(AssistantConversation)
            .where(AssistantConversation.id == conversation_id)
            .values(last_message_at=func.now())
        )

    business_name = business.name_ne if language == "ne" and business.name_ne else business.name
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": system_prompt(
                business_name=business_name,
                language=language,
                role=role,
                today=today,
                pending=[{"tool": action.tool_name, "preview": action.preview} for action in live],
            ),
        },
        *history,
        {"role": "user", "content": data.text},
    ]
    definitions = tools.definitions(role)

    sources: list[Any] = [data.text, today_line(today)]
    cards: list[dict[str, Any]] = []
    tool_rows: list[dict[str, Any]] = []
    proposals: list[PendingAction] = []
    replaced: list[uuid.UUID] = []
    usage: dict[str, int] = {}
    final: str | None = None

    for _ in range(MAX_ROUNDS):
        try:
            reply = await llm.chat(messages, definitions)
        except LLMRateLimited:
            raise _error(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "assistant_busy",
                "The assistant is busy right now; try again in a minute",
            ) from None
        except LLMNotConfigured:
            raise _error(
                status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_not_configured", "The assistant isn't set up yet"
            ) from None
        except LLMError as exc:
            logger.warning("assistant provider failed: %s", exc)
            raise _error(
                status.HTTP_502_BAD_GATEWAY, "assistant_failed", "The assistant couldn't answer; try again"
            ) from None
        for key, value in reply.usage.items():
            if isinstance(value, int):
                usage[key] = usage.get(key, 0) + value

        if not reply.tool_calls:
            final = (reply.content or "").strip() or None
            break

        messages.append(reply.raw_message)
        for call in reply.tool_calls:
            if call.name in tools.PROPOSERS and len(proposals) >= MAX_PROPOSALS:
                result: dict[str, Any] = {
                    "error": "too_many_records",
                    "message": f"At most {MAX_PROPOSALS} records per message; ask the user to send the rest next.",
                }
                card = action = None
            else:
                result, card, action, cancelled = await _run_tool(
                    factory, user, business_id, role, conversation_id, call, replace_earlier=not proposals
                )
                replaced += cancelled
            messages.append(_tool_message(call, result))
            sources.append(result)
            if card:
                cards.append(card)
            if action is not None:
                proposals.append(action)
            tool_rows.append({"tool_name": call.name[:60], "tool_args": _safe_json(call.arguments), "tool_result": result})

    if proposals:
        # Product look-ups made while preparing a record would only clutter it.
        cards = [card for card in cards if card["type"] != "products" or card.get("low_stock")]

    guarded = False
    if final and unsupported_figures(final, sources):
        logger.info("assistant reply replaced: unsupported figures %s", unsupported_figures(final, sources))
        guarded = True
        final = None
    if not final:
        text = FALLBACK[language if language in FALLBACK else "ne"]
        final = text["action"] if proposals else text["cards"] if cards else text["none"]

    async with user_session(factory, user) as db:
        for row in tool_rows:
            await db.execute(
                insert(AssistantMessage).values(
                    conversation_id=conversation_id,
                    business_id=business_id,
                    user_id=user.id,
                    role="tool",
                    **row,
                )
            )
        message_id = await db.scalar(
            insert(AssistantMessage)
            .values(
                conversation_id=conversation_id,
                business_id=business_id,
                user_id=user.id,
                role="assistant",
                content=final[:4000],
                guarded=guarded,
                latency_ms=int((time.monotonic() - started) * 1000),
                token_usage=usage or None,
            )
            .returning(AssistantMessage.id)
        )
        await db.execute(
            update(AssistantConversation)
            .where(AssistantConversation.id == conversation_id)
            .values(last_message_at=func.now())
        )

    return AssistantReply(
        conversation_id=conversation_id,
        message_id=message_id,
        text=final,
        guarded=guarded,
        cards=cards,
        pending_actions=[_action_out(action) for action in proposals],
        replaced_action_ids=replaced,
        remaining_today=max(daily_limit - used - 1, 0),
    )


# ── voice ────────────────────────────────────────────────────────────


async def transcribe(
    factory: async_sessionmaker[AsyncSession],
    transcriber_factory: Callable[[], Transcriber],
    daily_limit: int,
    max_seconds: float,
    user: AuthenticatedUser,
    business_id: uuid.UUID,
    audio: bytes,
) -> TranscriptOut:
    """Recording in, transcript out. Nothing is stored: the user sees the
    transcript, may edit it, and sends it as an ordinary message — which is
    what counts towards the daily cap."""
    try:
        transcriber = transcriber_factory()
    except LLMNotConfigured:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_not_configured", "The assistant isn't set up yet"
        ) from None
    async with user_session(factory, user) as db:
        await get_role(db, user, business_id)
        if await _used_today(db, business_id) >= daily_limit:
            raise _error(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "assistant_limit_reached",
                "Today's assistant messages are used up; the buttons still work",
            )
        language = (await db.scalar(select(User.preferred_language).where(User.id == user.id))) or "ne"
    try:
        info = check_wav(audio, max_seconds)
    except BadAudio as bad:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, bad.code, bad.message) from None
    try:
        text = await transcriber.transcribe(audio, language)
    except LLMRateLimited:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_busy", "The assistant is busy right now; try again in a minute"
        ) from None
    except LLMNotConfigured:
        raise _error(
            status.HTTP_503_SERVICE_UNAVAILABLE, "assistant_not_configured", "The assistant isn't set up yet"
        ) from None
    except LLMError as exc:
        logger.warning("transcription failed: %s", exc)
        raise _error(status.HTTP_502_BAD_GATEWAY, "transcription_failed", "Couldn't make out the recording; try again") from None
    return TranscriptOut(text=text[:1000], seconds=info.seconds)


def _safe_json(raw: str) -> Any:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"raw": str(raw)[:2000]}


# ── confirm / cancel ─────────────────────────────────────────────────


async def _locked_action(db: AsyncSession, business_id: uuid.UUID, action_id: uuid.UUID) -> PendingAction:
    action = await db.scalar(
        select(PendingAction)
        .where(PendingAction.id == action_id, PendingAction.business_id == business_id)
        .with_for_update()
    )
    if action is None:  # also: someone else's proposal (RLS hides it)
        raise _error(status.HTTP_404_NOT_FOUND, "action_not_found", "That request wasn't found")
    return action


async def confirm_action(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, action_id: uuid.UUID
) -> PendingActionOut:
    await get_role(db, user, business_id)
    action = await _locked_action(db, business_id, action_id)
    if action.status == "confirmed":
        return _action_out(action)  # a repeated tap: already done, nothing recorded twice
    if action.status == "cancelled":
        raise _error(status.HTTP_409_CONFLICT, "action_cancelled", "This was cancelled; ask again")
    if action.status == "expired" or action.expires_at <= _now():
        raise _error(status.HTTP_409_CONFLICT, "action_expired", "This has expired; ask again")

    result_type, result_id = await tools.execute_action(
        db, user, business_id, action.id, action.tool_name, action.validated_args
    )
    try:
        await db.execute(
            update(PendingAction)
            .where(PendingAction.id == action.id)
            .values(status="confirmed", decided_at=func.now(), result_type=result_type, result_id=result_id)
        )
    except DBAPIError as exc:
        mapped = http_error_from_db(exc)
        raise (mapped or exc) from None
    await db.refresh(action)
    return _action_out(action)


async def cancel_action(
    db: AsyncSession, user: AuthenticatedUser, business_id: uuid.UUID, action_id: uuid.UUID
) -> PendingActionOut:
    await get_role(db, user, business_id)
    action = await _locked_action(db, business_id, action_id)
    if action.status == "pending":
        await db.execute(
            update(PendingAction)
            .where(PendingAction.id == action.id)
            .values(status="cancelled", decided_at=func.now())
        )
        await db.refresh(action)
    elif action.status == "confirmed":
        raise _error(status.HTTP_409_CONFLICT, "action_already_confirmed", "This was already saved")
    return _action_out(action)
