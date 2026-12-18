"""Speech-to-Text Service & Objective Voice Delivery Metrics (Phase 10)."""

import io
import re
import time
from typing import Any, Optional

import openai
from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, VoiceProcessingError, VoiceValidationError
from backend.app.core.logging import get_logger
from backend.app.schemas.voice import TranscriptionResult, VoiceDeliveryMetrics

logger = get_logger("services.voice.stt")

_FILLER_PATTERN = re.compile(r"\b(um+|uh+|ah+|er+|hmm+|like|you know|actually|basically)\b", re.IGNORECASE)


def compute_delivery_metrics(
    transcript: str,
    duration_seconds: Optional[float],
    segments: Optional[list[Any]] = None,
) -> Optional[VoiceDeliveryMetrics]:
    """Compute objective, non-judgmental delivery metrics only when reliably measurable."""
    words = [w for w in re.findall(r"\b\w+\b", transcript)]
    word_count = len(words)
    if word_count == 0:
        return None

    # Only compute pace/rate when duration is reliably >= 2 seconds and enough words exist
    if duration_seconds is None or duration_seconds < 2.0 or word_count < 5:
        return VoiceDeliveryMetrics(
            word_count=word_count,
            duration_seconds=round(duration_seconds, 2) if duration_seconds is not None else None,
        )

    minutes = duration_seconds / 60.0
    wpm = round(word_count / minutes, 1) if minutes > 0 else None
    filler_count = len(_FILLER_PATTERN.findall(transcript))
    filler_rate = round(filler_count / minutes, 1) if minutes > 0 else None

    long_pauses: Optional[int] = None
    if segments and len(segments) >= 2:
        pauses = 0
        for idx in range(1, len(segments)):
            prev_end = getattr(segments[idx - 1], "end", None)
            if prev_end is None and isinstance(segments[idx - 1], dict):
                prev_end = segments[idx - 1].get("end")
            curr_start = getattr(segments[idx], "start", None)
            if curr_start is None and isinstance(segments[idx], dict):
                curr_start = segments[idx].get("start")
            if prev_end is not None and curr_start is not None and (float(curr_start) - float(prev_end)) >= 2.0:
                pauses += 1
        long_pauses = pauses

    return VoiceDeliveryMetrics(
        word_count=word_count,
        duration_seconds=round(duration_seconds, 2),
        speaking_pace_wpm=wpm,
        filler_word_count=filler_count,
        filler_word_rate_per_min=filler_rate,
        long_pause_count=long_pauses,
    )


def transcribe_audio(
    audio_bytes: bytes,
    audio_format: str,
    settings: Settings,
    *,
    language: Optional[str] = None,
    duration_hint_seconds: Optional[float] = None,
    openai_client: Optional[OpenAI] = None,
) -> TranscriptionResult:
    """Transcribe candidate audio via OpenAI STT without inventing or altering words."""
    if openai_client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to use Voice Mode."
            )
        openai_client = OpenAI(api_key=settings.openai_api_key)

    audio_file = io.BytesIO(audio_bytes)
    audio_file.name = f"candidate_answer.{audio_format}"

    stt_kwargs: dict[str, Any] = {
        "model": settings.stt_model,
        "file": audio_file,
        "prompt": (
            "Transcribe verbatim in English or Hinglish as spoken. "
            "Preserve technical terms, APIs, frameworks, and programming languages accurately."
        ),
    }
    effective_lang = (language or settings.voice_default_language or "").strip() or None
    if effective_lang:
        stt_kwargs["language"] = effective_lang
    if settings.stt_model == "whisper-1":
        stt_kwargs["response_format"] = "verbose_json"

    start = time.perf_counter()
    response = None
    last_exc: Optional[Exception] = None
    for attempt in range(2):
        try:
            audio_file.seek(0)
            response = openai_client.audio.transcriptions.create(**stt_kwargs)
            break
        except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError) as exc:
            last_exc = exc
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise VoiceProcessingError(
                f"Speech-to-Text service temporarily unavailable: {exc.__class__.__name__}"
            ) from exc
        except openai.APIError as exc:
            raise VoiceProcessingError(f"Speech-to-Text API error: {exc}") from exc

    if response is None:
        raise VoiceProcessingError(f"Speech-to-Text failed: {last_exc}")

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    transcript_text = (getattr(response, "text", None) or "").strip()
    if not transcript_text:
        raise VoiceValidationError(
            "No intelligible speech was detected in the recording. Please try speaking again or switch to text mode."
        )

    detected_lang = getattr(response, "language", None) or effective_lang
    api_duration = getattr(response, "duration", None)
    effective_duration = float(api_duration) if api_duration is not None else duration_hint_seconds
    segments = getattr(response, "segments", None)

    metrics = compute_delivery_metrics(transcript_text, effective_duration, segments=segments)
    needs_review = len(transcript_text.split()) < 3

    logger.info(
        "STT completed (model=%s, lang=%s, chars=%d, latency_ms=%.1f)",
        settings.stt_model,
        detected_lang or "auto",
        len(transcript_text),
        latency_ms,
    )
    return TranscriptionResult(
        transcript=transcript_text,
        detected_language=detected_lang,
        duration_seconds=round(effective_duration, 2) if effective_duration is not None else None,
        stt_model=settings.stt_model,
        stt_latency_ms=latency_ms,
        needs_review=needs_review,
        delivery_metrics=metrics,
    )
