"""Talking to the language model.

One adapter for any provider that offers an OpenAI-compatible
`/chat/completions` endpoint with tool calling — which covers the free tiers
of Google Gemini, Groq and OpenRouter, and a local Ollama. Switching provider
is configuration only (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL).

The model only ever sees what the orchestrator sends it. It never gets a
database handle, an id it could use to reach another business, or the key.
"""

import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx2

logger = logging.getLogger(__name__)


class LLMError(Exception):
    """The provider failed or answered with something unusable."""


class LLMNotConfigured(LLMError):
    """No key or model set — the assistant is switched off."""


class LLMRateLimited(LLMError):
    """The provider's (free-tier) quota is used up for now."""


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str  # JSON text, exactly as the model produced it


@dataclass
class LLMReply:
    content: str | None
    tool_calls: list[ToolCall]
    # The assistant message to send back on the next round, unchanged — some
    # providers attach data to tool calls that must be echoed (e.g. Gemini's
    # thought signatures).
    raw_message: dict[str, Any]
    usage: dict[str, Any] = field(default_factory=dict)


class LLMClient(Protocol):
    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply: ...


class OpenAICompatibleClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: float,
        transport: httpx2.AsyncBaseTransport | None = None,  # tests only
    ) -> None:
        if not api_key or not model:
            raise LLMNotConfigured("LLM_API_KEY and LLM_MODEL must be set")
        self._url = normalise_base_url(base_url) + "/chat/completions"
        self._headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
        # Model lists show ids as "models/gemini-…"; the chat endpoint wants the bare id.
        self._model = model.strip().removeprefix("models/")
        self._timeout = timeout
        self._transport = transport

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMReply:
        body: dict[str, Any] = {"model": self._model, "messages": messages}
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            async with httpx2.AsyncClient(timeout=self._timeout, transport=self._transport) as client:
                response = await client.post(self._url, headers=self._headers, json=body)
        except httpx2.TimeoutException as exc:
            raise LLMError("The assistant took too long to answer") from exc
        except httpx2.HTTPError as exc:
            raise LLMError(f"Could not reach the assistant provider: {type(exc).__name__}") from exc

        if response.status_code in (429, 503):
            # 429: free-tier quota used up; 503: the provider is overloaded ("high demand").
            raise LLMRateLimited(f"Provider busy ({response.status_code})")
        if response.status_code in (401, 403):
            # Never log the key; the status and a short body are enough.
            logger.error("LLM provider refused the key: %s %s", response.status_code, response.text[:300])
            raise LLMNotConfigured("The provider refused the API key")
        if response.status_code >= 400:
            logger.error("LLM provider error: %s %s", response.status_code, response.text[:500])
            raise LLMError(f"Provider error {response.status_code}")

        try:
            data = response.json()
            message = data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("Unexpected reply from the provider") from exc
        return parse_message(message, data.get("usage") or {})


GEMINI_OPENAI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


def normalise_base_url(base_url: str) -> str:
    """Accept a pasted Gemini *native* URL (…/v1beta/models/x:generateContent)
    and use Gemini's OpenAI-compatible endpoint instead."""
    url = base_url.strip().rstrip("/")
    if "generativelanguage.googleapis.com" in url and "/openai" not in url:
        return GEMINI_OPENAI_BASE
    return url.removesuffix("/chat/completions")


def parse_message(message: dict[str, Any], usage: dict[str, Any]) -> LLMReply:
    raw = {"role": "assistant", "content": message.get("content")}
    calls: list[ToolCall] = []
    raw_calls: list[dict[str, Any]] = []
    for call in message.get("tool_calls") or []:
        function = call.get("function") or {}
        name = function.get("name")
        if not name:
            continue
        arguments = function.get("arguments")
        if not isinstance(arguments, str):
            arguments = json.dumps(arguments or {})
        call_id = call.get("id") or f"call_{uuid.uuid4().hex[:12]}"
        calls.append(ToolCall(id=call_id, name=name, arguments=arguments))
        raw_calls.append({**call, "id": call_id, "type": "function", "function": {**function, "arguments": arguments}})
    if raw_calls:
        raw["tool_calls"] = raw_calls
    content = message.get("content")
    if isinstance(content, list):  # some providers return content parts
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        raw["content"] = content
    return LLMReply(content=content or None, tool_calls=calls, raw_message=raw, usage=usage)


def client_from_settings(settings: Any) -> LLMClient:
    return OpenAICompatibleClient(
        settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout_seconds
    )
