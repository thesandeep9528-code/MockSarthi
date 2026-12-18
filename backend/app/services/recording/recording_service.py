"""Recording Controller, Lifecycle, Playback, and Confirmed Deletion Service (Phase 13)."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    DatabaseConnectionError,
    MockSarthiError,
    RecordingStateError,
    RecordingValidationError,
)
from backend.app.core.logging import get_logger
from backend.app.models.recording import InterviewRecordingRecord
from backend.app.schemas.recording import (
    RecordingMetadataResponse,
    RecordingPlaybackAccessResponse,
)
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
    _record_event,
)
from backend.app.services.recording.storage_adapter import (
    delete_recording_object,
    generate_s3_presigned_url,
    read_local_recording_path,
    save_recording_object,
    sign_playback_token,
    validate_recording_bytes,
    verify_playback_token,
)

logger = get_logger("services.recording.controller")

ACTIVE_RECORDING_STATES = {"RECORDING", "PAUSED", "STOPPING", "UPLOADING"}


def _to_metadata_response(rec: InterviewRecordingRecord) -> RecordingMetadataResponse:
    return RecordingMetadataResponse(
        id=rec.id,
        session_id=rec.session_id,
        recording_type=rec.recording_type,  # type: ignore[arg-type]
        recording_state=rec.recording_state,  # type: ignore[arg-type]
        consent_granted=rec.consent_granted,
        consent_timestamp=rec.consent_timestamp,
        storage_provider=rec.storage_provider,
        file_format=rec.file_format,
        file_size_bytes=rec.file_size_bytes,
        duration_seconds=rec.duration_seconds,
        upload_status=rec.upload_status,
        processing_status=rec.processing_status,
        error_message=rec.error_message,
        started_at=rec.started_at,
        stopped_at=rec.stopped_at,
        created_at=rec.created_at,
    )


def _get_recording_or_404(db: Session, recording_id: str) -> InterviewRecordingRecord:
    rec = db.get(InterviewRecordingRecord, recording_id)
    if rec is None:
        raise MockSarthiError("Recording not found.", status_code=404)
    return rec


def _check_recording_ownership(
    db: Session,
    rec: InterviewRecordingRecord,
    candidate_session_id: Optional[str],
) -> None:
    sess = _get_session_or_404(db, rec.session_id)
    _assert_session_ownership(sess, candidate_session_id)


def save_recording_consent(
    db: Session,
    session_id: str,
    *,
    recording_type: str,
    consent_granted: bool,
    candidate_session_id: Optional[str] = None,
) -> RecordingMetadataResponse:
    """Record explicit candidate consent decision (never preselected)."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = InterviewRecordingRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        candidate_session_id=candidate_session_id or sess.candidate_session_id,
        recording_type=recording_type,
        recording_state="NOT_STARTED" if consent_granted else "CONSENT_PENDING",
        consent_granted=bool(consent_granted),
        consent_timestamp=datetime.now(timezone.utc),
        upload_status="pending",
        processing_status="pending",
    )
    db.add(rec)
    _record_event(
        db,
        session_id=session_id,
        event_type="RECORDING_CONSENT_UPDATED",
        details={"recording_id": rec.id, "recording_type": recording_type, "consent_granted": consent_granted},
    )
    db.commit()
    db.refresh(rec)
    return _to_metadata_response(rec)


def start_recording_session(
    db: Session,
    session_id: str,
    *,
    recording_type: str,
    consent_granted: bool,
    settings: Settings,
    candidate_session_id: Optional[str] = None,
) -> RecordingMetadataResponse:
    """Start a consented recording; rejects unconsented or duplicate active recordings."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    if not consent_granted:
        raise RecordingValidationError(
            "Explicit user consent is required before recording can begin."
        )

    existing_active = db.execute(
        select(InterviewRecordingRecord).where(
            InterviewRecordingRecord.session_id == session_id,
            InterviewRecordingRecord.recording_state.in_(list(ACTIVE_RECORDING_STATES)),
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise RecordingStateError(
            "A recording is already active for this interview session. Stop it before starting another."
        )

    now = datetime.now(timezone.utc)
    rec = InterviewRecordingRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        candidate_session_id=candidate_session_id or sess.candidate_session_id,
        recording_type=recording_type,
        recording_state="RECORDING",
        consent_granted=True,
        consent_timestamp=now,
        storage_provider=settings.recording_storage_provider,
        upload_status="pending",
        processing_status="pending",
        started_at=now,
    )
    db.add(rec)
    _record_event(
        db,
        session_id=session_id,
        event_type="RECORDING_STARTED",
        details={"recording_id": rec.id, "recording_type": recording_type},
    )
    db.commit()
    db.refresh(rec)
    return _to_metadata_response(rec)


def update_recording_state(
    db: Session,
    recording_id: str,
    *,
    target_state: str,
    duration_seconds: Optional[float] = None,
    error_message: Optional[str] = None,
    candidate_session_id: Optional[str] = None,
) -> RecordingMetadataResponse:
    """Enforce valid recording state transitions (PAUSED, RECORDING, STOPPING, FAILED)."""
    rec = _get_recording_or_404(db, recording_id)
    _check_recording_ownership(db, rec, candidate_session_id)

    allowed: dict[str, set[str]] = {
        "RECORDING": {"PAUSED", "STOPPING", "FAILED"},
        "PAUSED": {"RECORDING", "STOPPING", "FAILED"},
        "STOPPING": {"FAILED"},
        "UPLOADING": {"FAILED"},
    }
    if target_state not in allowed.get(rec.recording_state, set()):
        raise RecordingStateError(
            f"Invalid recording state transition: '{rec.recording_state}' -> '{target_state}'."
        )

    rec.recording_state = target_state
    if duration_seconds is not None:
        rec.duration_seconds = duration_seconds
    if error_message:
        rec.error_message = error_message
    if target_state in {"STOPPING", "FAILED"}:
        rec.stopped_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(rec)
    return _to_metadata_response(rec)


def auto_stop_active_recordings_for_session(db: Session, session_id: str) -> int:
    """Automatically transition active recordings to STOPPING when an interview ends."""
    active_rows = db.execute(
        select(InterviewRecordingRecord).where(
            InterviewRecordingRecord.session_id == session_id,
            InterviewRecordingRecord.recording_state.in_(["RECORDING", "PAUSED"]),
        )
    ).scalars().all()
    if not active_rows:
        return 0

    now = datetime.now(timezone.utc)
    for rec in active_rows:
        rec.recording_state = "STOPPING"
        rec.stopped_at = now
        _record_event(
            db,
            session_id=session_id,
            event_type="RECORDING_AUTO_STOPPED",
            details={"recording_id": rec.id},
        )
    return len(active_rows)


def upload_recording_media(
    db: Session,
    recording_id: str,
    *,
    media_bytes: bytes,
    filename: Optional[str],
    content_type: Optional[str],
    duration_seconds: Optional[float],
    settings: Settings,
    candidate_session_id: Optional[str] = None,
) -> RecordingMetadataResponse:
    """Validate and upload recorded media to private storage, marking SAVED or FAILED."""
    rec = _get_recording_or_404(db, recording_id)
    _check_recording_ownership(db, rec, candidate_session_id)

    if not rec.consent_granted:
        raise RecordingValidationError("Cannot upload media without explicit recording consent.")
    if rec.recording_state == "SAVED":
        raise RecordingStateError("Recording has already been uploaded and saved.")
    if rec.recording_state not in {"RECORDING", "PAUSED", "STOPPING", "UPLOADING"}:
        raise RecordingStateError(
            f"Cannot upload recording in '{rec.recording_state}' state."
        )

    rec.recording_state = "UPLOADING"
    rec.upload_status = "uploading"
    db.commit()

    try:
        fmt = validate_recording_bytes(
            media_bytes,
            settings,
            filename=filename,
            content_type=content_type,
        )
        provider, storage_key = save_recording_object(
            media_bytes,
            session_id=rec.session_id,
            file_format=fmt,
            settings=settings,
        )
    except MockSarthiError as exc:
        rec.recording_state = "FAILED"
        rec.upload_status = "failed"
        rec.processing_status = "failed"
        rec.error_message = exc.message
        rec.stopped_at = rec.stopped_at or datetime.now(timezone.utc)
        db.commit()
        raise

    rec.storage_provider = provider
    rec.storage_key = storage_key
    rec.file_format = fmt
    rec.file_size_bytes = len(media_bytes)
    if duration_seconds is not None:
        rec.duration_seconds = duration_seconds
    rec.recording_state = "SAVED"
    rec.upload_status = "completed"
    rec.processing_status = "ready"
    rec.error_message = None
    rec.stopped_at = rec.stopped_at or datetime.now(timezone.utc)
    _record_event(
        db,
        session_id=rec.session_id,
        event_type="RECORDING_SAVED",
        details={"recording_id": rec.id, "size_bytes": len(media_bytes), "format": fmt},
    )
    db.commit()
    db.refresh(rec)
    return _to_metadata_response(rec)


def list_session_recordings(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> list[RecordingMetadataResponse]:
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rows = db.execute(
        select(InterviewRecordingRecord)
        .where(InterviewRecordingRecord.session_id == session_id)
        .order_by(desc(InterviewRecordingRecord.created_at))
    ).scalars().all()
    return [_to_metadata_response(r) for r in rows]


def generate_playback_access(
    db: Session,
    recording_id: str,
    settings: Settings,
    candidate_session_id: Optional[str] = None,
) -> RecordingPlaybackAccessResponse:
    """Create a short-lived authorized playback URL for a SAVED recording."""
    rec = _get_recording_or_404(db, recording_id)
    _check_recording_ownership(db, rec, candidate_session_id)

    if rec.recording_state != "SAVED" or not rec.storage_key:
        raise RecordingStateError("Recording media is not available for playback.")

    if rec.storage_provider == "s3":
        url, expires_dt = generate_s3_presigned_url(rec.storage_key, settings)
    else:
        token, expires_ts, expires_dt = sign_playback_token(rec.id, rec.session_id, settings)
        url = f"/api/v1/recordings/{rec.id}/stream?token={token}&expires={expires_ts}"

    return RecordingPlaybackAccessResponse(
        recording_id=rec.id,
        session_id=rec.session_id,
        recording_type=rec.recording_type,  # type: ignore[arg-type]
        file_format=rec.file_format or "webm",
        playback_url=url,
        expires_at=expires_dt,
    )


def resolve_authorized_stream_file(
    db: Session,
    recording_id: str,
    *,
    token: str,
    expires_ts: int,
    settings: Settings,
) -> tuple[Path, str]:
    """Validate short-lived HMAC token and return private local media Path + MIME type."""
    rec = _get_recording_or_404(db, recording_id)
    if not verify_playback_token(rec.id, rec.session_id, token, expires_ts, settings):
        raise MockSarthiError("Playback URL is invalid or has expired.", status_code=403)
    if rec.recording_state != "SAVED" or not rec.storage_key:
        raise MockSarthiError("Recording media is unavailable.", status_code=404)

    path = read_local_recording_path(rec.storage_key, settings)
    fmt = rec.file_format or "webm"
    if rec.recording_type == "audio":
        mime = f"audio/{'mpeg' if fmt == 'mp3' else fmt}"
    else:
        mime = f"video/{fmt}"
    return path, mime


def delete_recording(
    db: Session,
    recording_id: str,
    *,
    confirm: bool,
    settings: Settings,
    candidate_session_id: Optional[str] = None,
) -> dict[str, str | bool]:
    """Delete actual stored media first, then remove DB metadata (never claims deleted on storage error)."""
    if not confirm:
        raise RecordingValidationError("Explicit confirmation (confirm=true) is required to delete a recording.")

    rec = _get_recording_or_404(db, recording_id)
    _check_recording_ownership(db, rec, candidate_session_id)

    # Delete stored object FIRST; if this raises RecordingStorageError, DB record remains intact.
    delete_recording_object(rec.storage_provider, rec.storage_key, settings)

    session_id = rec.session_id
    try:
        db.delete(rec)
        _record_event(
            db,
            session_id=session_id,
            event_type="RECORDING_DELETED",
            details={"recording_id": recording_id},
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise DatabaseConnectionError("Storage deleted, but failed to update recording metadata.") from exc

    return {"recording_id": recording_id, "deleted": True}
