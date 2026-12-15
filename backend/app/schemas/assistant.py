"""Request/response schemas for the assistant (Phase 6)."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, StringConstraints

from app.schemas.identity import _Input

MessageText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
ActionStatus = Literal["pending", "confirmed", "cancelled", "expired"]


class AssistantMessageIn(_Input):
    text: MessageText
    # Continue this conversation (if it's still open); omit to start a new one.
    conversation_id: uuid.UUID | None = None
    # "voice": the text is a transcript the user saw (and could edit) before sending.
    input_mode: Literal["text", "voice"] = "text"


class TranscriptOut(BaseModel):
    # Empty when no words were heard.
    text: str
    seconds: float


class PendingActionOut(BaseModel):
    id: uuid.UUID
    tool_name: str
    status: ActionStatus
    # Exactly what Confirm will record — built by the backend from real
    # prices and stock, never from the model's text.
    preview: dict[str, Any]
    expires_at: datetime
    result_type: Literal["transaction", "product", "customer"] | None = None
    result_id: uuid.UUID | None = None


class AssistantReply(BaseModel):
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    text: str
    # The reply quoted a figure no tool returned, so it was replaced.
    guarded: bool
    # Data straight from the tools, for the app to show as cards
    # (products, summary, transactions). Figures are shown from here.
    cards: list[dict[str, Any]]
    # Records prepared by this message, waiting for the user's Confirm.
    pending_actions: list[PendingActionOut]
    # Unconfirmed records from earlier messages that this message's records replaced.
    replaced_action_ids: list[uuid.UUID]
    remaining_today: int


class AssistantStatus(BaseModel):
    # False until LLM_API_KEY and LLM_MODEL are set on the server.
    configured: bool
    daily_limit: int
    used_today: int
    remaining_today: int
