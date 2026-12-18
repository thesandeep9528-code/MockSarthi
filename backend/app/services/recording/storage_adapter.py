"""Private Recording Storage Adapter (Local Private Dir + Optional S3) (Phase 13)."""

from datetime import datetime, timedelta, timezone
import hashlib
import hmac
from pathlib import Path
import secrets
from typing import Optional
import uuid

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConfigurationError,
    RecordingStorageError,
    RecordingValidationError,
)
from backend.app.core.logging import get_logger

logger = get_logger("services.recording.storage")

_EPHEMERAL_FALLBACK_SECRET = secrets.token_hex(32)

SUPPORTED_RECORDING_FORMATS = {"webm", "mp4", "ogg", "wav", "mp3"}
MIME_TO_RECORDING_FORMAT = {
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/ogg": "ogg",
    "video/mp4": "mp4",
    "audio/mp4": "mp4",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
}


def resolve_recording_format(
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
) -> str:
    fmt = ""
    if content_type:
        base_ct = content_type.split(";")[0].strip().lower()
        fmt = MIME_TO_RECORDING_FORMAT.get(base_ct, "")
    if not fmt and filename and "." in filename:
        fmt = filename.rsplit(".", 1)[-1].strip().lower()
    if fmt not in SUPPORTED_RECORDING_FORMATS:
        raise RecordingValidationError(
            f"Unsupported recording format '{fmt or 'unknown'}'. "
            f"Supported: {', '.join(sorted(SUPPORTED_RECORDING_FORMATS))}."
        )
    return fmt


def validate_recording_bytes(
    data: bytes,
    settings: Settings,
    *,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
) -> str:
    if not data or len(data) < 256:
        raise RecordingValidationError("Recording payload is empty or incomplete.")
    max_bytes = settings.recording_max_file_mb * 1024 * 1024
    if len(data) > max_bytes:
        raise RecordingValidationError(
            f"Recording exceeds maximum allowed size of {settings.recording_max_file_mb} MB."
        )
    return resolve_recording_format(filename=filename, content_type=content_type)


def _get_signing_secret(settings: Settings) -> bytes:
    secret = (settings.recording_token_secret or "").strip() or _EPHEMERAL_FALLBACK_SECRET
    return secret.encode("utf-8")


def sign_playback_token(
    recording_id: str,
    session_id: str,
    settings: Settings,
    ttl_seconds: Optional[int] = None,
) -> tuple[str, int, datetime]:
    ttl = ttl_seconds if ttl_seconds is not None else settings.recording_signed_url_ttl_seconds
    expires_dt = datetime.now(timezone.utc) + timedelta(seconds=max(1, ttl))
    expires_ts = int(expires_dt.timestamp())
    msg = f"{recording_id}:{session_id}:{expires_ts}".encode("utf-8")
    sig = hmac.new(_get_signing_secret(settings), msg, hashlib.sha256).hexdigest()
    return sig, expires_ts, expires_dt


def verify_playback_token(
    recording_id: str,
    session_id: str,
    token: str,
    expires_ts: int,
    settings: Settings,
) -> bool:
    now_ts = int(datetime.now(timezone.utc).timestamp())
    if expires_ts < now_ts:
        return False
    msg = f"{recording_id}:{session_id}:{expires_ts}".encode("utf-8")
    expected = hmac.new(_get_signing_secret(settings), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, token)


def _safe_session_segment(session_id: str) -> str:
    return "".join(ch for ch in session_id if ch.isalnum() or ch in {"-", "_"})[:64] or "session"


def _build_s3_client(settings: Settings):
    if not settings.recording_s3_bucket or not settings.recording_s3_access_key_id or not settings.recording_s3_secret_access_key:
        raise ConfigurationError(
            "S3 recording storage selected, but RECORDING_S3_BUCKET / credentials are missing."
        )
    try:
        import boto3  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ConfigurationError(
            "S3 recording storage requires 'boto3' installed. Use RECORDING_STORAGE_PROVIDER=local or install boto3."
        ) from exc

    kwargs = {
        "aws_access_key_id": settings.recording_s3_access_key_id,
        "aws_secret_access_key": settings.recording_s3_secret_access_key,
    }
    if settings.recording_s3_region:
        kwargs["region_name"] = settings.recording_s3_region
    if settings.recording_s3_endpoint_url:
        kwargs["endpoint_url"] = settings.recording_s3_endpoint_url
    return boto3.client("s3", **kwargs)


def save_recording_object(
    data: bytes,
    session_id: str,
    file_format: str,
    settings: Settings,
) -> tuple[str, str]:
    """Store recording in private local or S3 storage via atomic temp-file write. Returns (provider, key)."""
    safe_sess = _safe_session_segment(session_id)
    object_name = f"{uuid.uuid4().hex}_{secrets.token_hex(8)}.{file_format}"
    storage_key = f"{safe_sess}/{object_name}"

    if settings.recording_storage_provider == "s3":
        client = _build_s3_client(settings)
        try:
            client.put_object(
                Bucket=settings.recording_s3_bucket,
                Key=storage_key,
                Body=data,
            )
            return "s3", storage_key
        except Exception as exc:
            raise RecordingStorageError(f"Failed to upload recording to S3: {exc}") from exc

    base_dir = settings.recording_storage_dir
    target_path = (base_dir / storage_key).resolve()
    if base_dir.resolve() not in target_path.parents:
        raise RecordingStorageError("Invalid recording storage path.")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target_path.with_suffix(f".{file_format}.tmp")
    try:
        tmp_path.write_bytes(data)
        tmp_path.replace(target_path)
    except OSError as exc:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise RecordingStorageError(f"Failed to write recording to private local storage: {exc}") from exc

    return "local", storage_key


def read_local_recording_path(storage_key: str, settings: Settings) -> Path:
    base_dir = settings.recording_storage_dir.resolve()
    candidate = (base_dir / storage_key).resolve()
    if base_dir not in candidate.parents or not candidate.exists():
        raise RecordingStorageError("Recording media file not found in private storage.")
    return candidate


def generate_s3_presigned_url(storage_key: str, settings: Settings) -> tuple[str, datetime]:
    client = _build_s3_client(settings)
    ttl = settings.recording_signed_url_ttl_seconds
    expires_dt = datetime.now(timezone.utc) + timedelta(seconds=ttl)
    try:
        url = client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.recording_s3_bucket, "Key": storage_key},
            ExpiresIn=ttl,
        )
        return url, expires_dt
    except Exception as exc:
        raise RecordingStorageError(f"Failed to generate signed playback URL: {exc}") from exc


def delete_recording_object(
    storage_provider: str,
    storage_key: Optional[str],
    settings: Settings,
) -> bool:
    """Delete actual media object and any leftover temp files. Raises RecordingStorageError on failure."""
    if not storage_key:
        return True

    if storage_provider == "s3":
        client = _build_s3_client(settings)
        try:
            client.delete_object(Bucket=settings.recording_s3_bucket, Key=storage_key)
            return True
        except Exception as exc:
            raise RecordingStorageError(f"Failed to delete S3 recording object: {exc}") from exc

    base_dir = settings.recording_storage_dir.resolve()
    target = (base_dir / storage_key).resolve()
    if base_dir not in target.parents:
        raise RecordingStorageError("Invalid storage key path during deletion.")

    try:
        tmp_path = target.with_name(target.name + ".tmp")
        if tmp_path.exists():
            tmp_path.unlink()
        if target.exists():
            target.unlink()
        return True
    except OSError as exc:
        raise RecordingStorageError(f"Failed to delete local recording file: {exc}") from exc
