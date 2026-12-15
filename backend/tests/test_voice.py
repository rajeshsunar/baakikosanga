"""Phase 7 voice: WAV checks and the transcriber (no network, no key)."""

import asyncio
import base64
import json
import struct
from typing import Any

import httpx2
import pytest

from app.ai.llm import LLMRateLimited, OpenAICompatibleClient
from app.ai.stt import NO_SPEECH, BadAudio, LLMTranscriber, check_wav, transcriber_from_settings


def wav(seconds: float, rate: int = 16000, channels: int = 1, bits: int = 16, fmt: int = 1) -> bytes:
    frames = int(seconds * rate)
    data = b"\x00\x01" * frames * channels if bits == 16 else b"\x00" * frames * channels
    block = channels * bits // 8
    header = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVE"
    header += b"fmt " + struct.pack("<IHHIIHH", 16, fmt, channels, rate, rate * block, block, bits)
    return header + b"data" + struct.pack("<I", len(data)) + data


def test_accepts_what_the_app_records() -> None:
    info = check_wav(wav(2.5), 30)
    assert info.sample_rate == 16000 and info.seconds == 2.5


@pytest.mark.parametrize(
    ("audio", "code"),
    [
        (b"not audio at all, just some bytes padding padding padding", "audio_not_wav"),
        (b"RIFF\x00\x00\x00\x00WEBM" + b"\x00" * 40, "audio_not_wav"),
        (wav(1, channels=2), "audio_format"),
        (wav(1, bits=8), "audio_format"),
        (wav(1, fmt=3), "audio_format"),  # float, not PCM
        (wav(1, rate=96000), "audio_format"),
        (wav(0.1), "audio_too_short"),
        (wav(31), "audio_too_long"),
    ],
)
def test_rejects_anything_else(audio: bytes, code: str) -> None:
    with pytest.raises(BadAudio) as caught:
        check_wav(audio, 30)
    assert caught.value.code == code


def test_skips_extra_chunks_before_the_audio() -> None:
    audio = wav(1)
    extra = b"LIST" + struct.pack("<I", 5) + b"abcde" + b"\x00"  # odd size → padding byte
    patched = audio[:36] + extra + audio[36:]
    assert check_wav(patched, 30).seconds == 1


def _transcriber(handler: Any) -> LLMTranscriber:
    return LLMTranscriber(OpenAICompatibleClient("https://x/v1", "k", "m", 5, httpx2.MockTransport(handler)))


def test_sends_the_recording_as_input_audio_and_returns_the_transcript() -> None:
    seen: dict[str, Any] = {}
    audio = wav(1)

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.update(json.loads(request.content))
        return httpx2.Response(200, json={"choices": [{"message": {"content": "  आज ५ वटा   कोक बेचियो\n"}}]})

    text = asyncio.run(_transcriber(handler).transcribe(audio, "ne"))
    assert text == "आज ५ वटा कोक बेचियो"
    assert "tools" not in seen
    parts = seen["messages"][0]["content"]
    assert "Devanagari" in parts[0]["text"] and "Nepali" in parts[0]["text"] and "not a question" in parts[0]["text"]
    assert parts[1]["type"] == "input_audio" and parts[1]["input_audio"]["format"] == "wav"
    assert base64.b64decode(parts[1]["input_audio"]["data"]) == audio


@pytest.mark.parametrize("content", [NO_SPEECH, "", None, f"  {NO_SPEECH}. "])
def test_no_speech_becomes_empty(content: str | None) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, json={"choices": [{"message": {"content": content}}]})

    assert asyncio.run(_transcriber(handler).transcribe(wav(1), "en")) == ""


def test_provider_busy_is_reported() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(429, json={})

    with pytest.raises(LLMRateLimited):
        asyncio.run(_transcriber(handler).transcribe(wav(1), "ne"))


def test_uses_the_text_model_unless_a_speech_model_is_set() -> None:
    class S:
        llm_base_url, llm_api_key, llm_timeout_seconds = "https://x/v1", "k", 5
        llm_model, stt_model = "text-model", ""

    assert transcriber_from_settings(S())._client._model == "text-model"  # type: ignore[attr-defined]
    S.stt_model = "audio-model"
    assert transcriber_from_settings(S())._client._model == "audio-model"  # type: ignore[attr-defined]


def test_rate_limiter_allows_a_burst_then_refuses_until_the_window_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import HTTPException

    from app.core import ratelimit

    clock = [100.0]
    monkeypatch.setattr(ratelimit.time, "monotonic", lambda: clock[0])
    limiter = ratelimit.RateLimiter(limit=3, window_seconds=60)
    for _ in range(3):
        limiter.check("u1")
    with pytest.raises(HTTPException) as refused:
        limiter.check("u1")
    assert refused.value.status_code == 429 and refused.value.headers["Retry-After"] == "61"
    limiter.check("u2")  # other users unaffected
    clock[0] += 60
    limiter.check("u1")  # window passed
