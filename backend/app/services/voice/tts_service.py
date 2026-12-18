"""Text-to-Speech Service using OpenAI Audio API (Phase 10)."""

import base64
import time
from typing import Optional

import openai
from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, VoiceProcessingError
from backend.app.core.logging import get_logger
from backend.app.schemas.voice import TTSResult

logger = get_logger("services.voice.tts")


def synthesize_speech(
    text: str,
    settings: Settings,
    *,
    voice: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> TTSResult:
    """Convert interviewer text into natural spoken MP3 audio (base64 encoded)."""
    clean_text = (text or "").strip()
    if not clean_text:
        raise VoiceProcessingError("Cannot synthesize speech from empty text.")

    if openai_client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to use Voice Mode."
            )
        openai_client = OpenAI(api_key=settings.openai_api_key)

    selected_voice = (voice or settings.tts_voice).strip() or "alloy"
    start = time.perf_counter()
    audio_bytes: Optional[bytes] = None

    for attempt in range(2):
        try:
            resp = openai_client.audio.speech.create(
                model=settings.tts_model,
                voice=selected_voice,
                input=clean_text,
                response_format="mp3",
                speed=settings.tts_speed,
            )
            audio_bytes = resp.read() if hasattr(resp, "read") else bytes(getattr(resp, "content", b""))
            break
        except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError) as exc:
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise VoiceProcessingError(
                f"Text-to-Speech service temporarily unavailable: {exc.__class__.__name__}"
            ) from exc
        except openai.APIError as exc:
            raise VoiceProcessingError(f"Text-to-Speech API error: {exc}") from exc

    if not audio_bytes:
        raise VoiceProcessingError("Text-to-Speech returned empty audio.")

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    encoded = base64.b64encode(audio_bytes).decode("ascii")
    logger.info(
        "TTS completed (model=%s, voice=%s, bytes=%d, latency_ms=%.1f)",
        settings.tts_model,
        selected_voice,
        len(audio_bytes),
        latency_ms,
    )
    return TTSResult(
        audio_base64=encoded,
        audio_format="mp3",
        tts_model=settings.tts_model,
        tts_voice=selected_voice,
        tts_latency_ms=latency_ms,
    )
