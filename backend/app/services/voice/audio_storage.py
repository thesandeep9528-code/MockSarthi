"""Audio Validation & Consent-Gated Private Storage Manager (Phase 10)."""

from pathlib import Path
from typing import Optional
import uuid

from backend.app.core.config import Settings
from backend.app.core.exceptions import VoiceValidationError
from backend.app.core.logging import get_logger

logger = get_logger("services.voice.audio_storage")

SUPPORTED_AUDIO_EXTENSIONS = {"webm", "wav", "mp3", "m4a", "ogg", "mp4", "mpeg", "mpga"}
CONTENT_TYPE_TO_EXT = {
    "audio/webm": "webm",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/m4a": "m4a",
    "audio/x-m4a": "m4a",
    "audio/ogg": "ogg",
    "video/webm": "webm",
}


def resolve_audio_format(
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    explicit_format: Optional[str] = None,
) -> str:
    """Resolve and validate supported audio container format."""
    candidate = (explicit_format or "").strip().lower().lstrip(".")
    if not candidate and content_type:
        base_ct = content_type.split(";")[0].strip().lower()
        candidate = CONTENT_TYPE_TO_EXT.get(base_ct, "")
    if not candidate and filename and "." in filename:
        candidate = filename.rsplit(".", 1)[-1].strip().lower()

    if candidate not in SUPPORTED_AUDIO_EXTENSIONS:
        raise VoiceValidationError(
            f"Unsupported audio format '{candidate or 'unknown'}'. "
            f"Supported formats: {', '.join(sorted(SUPPORTED_AUDIO_EXTENSIONS))}."
        )
    return candidate


def validate_audio_payload(
    audio_bytes: bytes,
    settings: Settings,
    *,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    explicit_format: Optional[str] = None,
    duration_seconds: Optional[float] = None,
) -> str:
    """Validate non-empty audio, format, size, and duration limits."""
    if not audio_bytes or len(audio_bytes) < settings.voice_min_audio_bytes:
        raise VoiceValidationError(
            "Recorded audio is empty or too short. Please speak clearly and try again."
        )

    max_bytes = settings.voice_max_audio_mb * 1024 * 1024
    if len(audio_bytes) > max_bytes:
        raise VoiceValidationError(
            f"Audio exceeds maximum allowed size of {settings.voice_max_audio_mb} MB."
        )

    if duration_seconds is not None and duration_seconds > settings.voice_max_audio_seconds:
        raise VoiceValidationError(
            f"Audio duration ({duration_seconds:.1f}s) exceeds maximum of {settings.voice_max_audio_seconds}s."
        )

    return resolve_audio_format(
        filename=filename,
        content_type=content_type,
        explicit_format=explicit_format,
    )


def save_consented_audio(
    audio_bytes: bytes,
    session_id: str,
    audio_format: str,
    settings: Settings,
    consent_granted: bool,
) -> Optional[str]:
    """Persist raw audio to private storage ONLY when explicit consent is granted."""
    if not consent_granted:
        return None

    safe_session = "".join(ch for ch in session_id if ch.isalnum() or ch in {"-", "_"})[:64]
    target_dir = settings.voice_audio_storage_dir / safe_session
    target_dir.mkdir(parents=True, exist_ok=True)
    file_path = target_dir / f"{uuid.uuid4()}.{audio_format}"
    file_path.write_bytes(audio_bytes)
    logger.info("Stored consented audio reference for session=%s (%d bytes)", safe_session, len(audio_bytes))
    return str(file_path)


def delete_stored_audio_file(storage_ref: Optional[str]) -> bool:
    """Delete a retained audio file from private storage if it exists."""
    if not storage_ref:
        return False
    path = Path(storage_ref)
    if path.exists() and path.is_file():
        path.unlink()
        return True
    return False
