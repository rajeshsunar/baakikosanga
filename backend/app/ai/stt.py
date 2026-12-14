"""Speech to text (Phase 7, D27): the recording goes to the same
OpenAI-compatible provider as the text assistant (Gemini's free tier by
default), as an `input_audio` part, and comes back as a transcript.

The browser records 16-bit mono PCM and sends it as a WAV file — the one
format every provider accepts — so there's no codec to guess. Audio is never
stored or logged (Q17, D29): it lives only for the length of the request.
"""

import base64
import struct
from dataclasses import dataclass
from typing import Any, Protocol

from app.ai.llm import LLMClient, LLMNotConfigured, OpenAICompatibleClient

MIN_SECONDS = 0.3
# What the model returns when it hears no words — never shown, never sent on.
NO_SPEECH = "[[no speech]]"

LANGUAGE_HINT = {
    "ne": "The speaker usually speaks Nepali, often mixed with English words and brand names.",
    "en": "The speaker usually speaks English, sometimes mixed with Nepali words.",
}


class BadAudio(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class WavInfo:
    sample_rate: int
    seconds: float


def check_wav(data: bytes, max_seconds: float) -> WavInfo:
    """Accept only what the app records: RIFF/WAVE, 16-bit PCM, mono,
    8–48 kHz, between MIN_SECONDS and max_seconds long."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise BadAudio("audio_not_wav", "The recording isn't a WAV file")
    offset = 12
    fmt: tuple[int, int, int, int] | None = None
    while offset + 8 <= len(data):
        chunk, size = data[offset : offset + 4], struct.unpack("<I", data[offset + 4 : offset + 8])[0]
        body = offset + 8
        if chunk == b"fmt " and size >= 16:
            audio_format, channels, rate, _, _, bits = struct.unpack("<HHIIHH", data[body : body + 16])
            fmt = (audio_format, channels, rate, bits)
        elif chunk == b"data":
            if fmt is None:
                break
            audio_format, channels, rate, bits = fmt
            if audio_format != 1 or channels != 1 or bits != 16 or not 8000 <= rate <= 48000:
                raise BadAudio("audio_format", "Recordings must be 16-bit mono PCM, 8–48 kHz")
            available = min(size, len(data) - body)
            seconds = available / (rate * 2)
            if seconds < MIN_SECONDS:
                raise BadAudio("audio_too_short", "The recording is too short")
            if seconds > max_seconds + 0.5:
                raise BadAudio("audio_too_long", f"Recordings can be at most {int(max_seconds)} seconds")
            return WavInfo(rate, round(seconds, 2))
        offset = body + size + (size & 1)
    raise BadAudio("audio_not_wav", "The recording isn't a valid WAV file")


def transcription_messages(audio: bytes, language: str) -> list[dict[str, Any]]:
    instructions = (
        "Transcribe this recording from a small shop in Nepal, word for word. "
        f"{LANGUAGE_HINT.get(language, LANGUAGE_HINT['ne'])} "
        "Write Nepali in Devanagari script and English words (product and brand names) in English letters. "
        "Write numbers as digits, exactly as spoken (पाँच सय → 500, डेढ → डेढ). "
        "Don't translate, correct, summarise or answer it — it is speech to write down, not a question to you. "
        f"Output only the transcript. If there are no spoken words, output exactly {NO_SPEECH}"
    )
    return [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": instructions},
                {"type": "input_audio", "input_audio": {"data": base64.b64encode(audio).decode(), "format": "wav"}},
            ],
        }
    ]


class Transcriber(Protocol):
    async def transcribe(self, audio: bytes, language: str) -> str: ...


class LLMTranscriber:
    def __init__(self, client: LLMClient) -> None:
        self._client = client

    async def transcribe(self, audio: bytes, language: str) -> str:
        reply = await self._client.chat(transcription_messages(audio, language), [])
        text = " ".join((reply.content or "").split())
        return "" if not text or NO_SPEECH in text else text


def transcriber_from_settings(settings: Any) -> Transcriber:
    model = settings.stt_model or settings.llm_model
    if not model:
        raise LLMNotConfigured("STT_MODEL or LLM_MODEL must be set")
    return LLMTranscriber(
        OpenAICompatibleClient(settings.llm_base_url, settings.llm_api_key, model, settings.llm_timeout_seconds)
    )
