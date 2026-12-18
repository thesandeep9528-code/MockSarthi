"""Consent-Gated Interview Transcript Generation, Correction & Deletion Service (Phase 13)."""

from datetime import datetime, timezone
from typing import Optional
import uuid

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import MockSarthiError, RecordingValidationError
from backend.app.models.interview import InterviewMessageRecord
from backend.app.models.recording import InterviewTranscriptRecord
from backend.app.models.voice import VoiceTurnRecord
from backend.app.schemas.recording import (
    InterviewTranscriptResponse,
    TranscriptSegment,
)
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
    _record_event,
)


def _to_transcript_response(rec: InterviewTranscriptRecord) -> InterviewTranscriptResponse:
    orig = [TranscriptSegment.model_validate(s) for s in (rec.segments_original or [])]
    corr = (
        [TranscriptSegment.model_validate(s) for s in rec.segments_corrected]
        if rec.segments_corrected is not None
        else None
    )
    return InterviewTranscriptResponse(
        id=rec.id,
        session_id=rec.session_id,
        consent_granted=rec.consent_granted,
        consent_timestamp=rec.consent_timestamp,
        source_mode=rec.source_mode,
        language=rec.language,
        status=rec.status,
        segments_original=orig,
        segments_corrected=corr,
        error_message=rec.error_message,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def save_transcript_consent(
    db: Session,
    session_id: str,
    *,
    consent_granted: bool,
    candidate_session_id: Optional[str] = None,
) -> InterviewTranscriptResponse:
    """Save separate explicit consent for interview transcript storage."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = db.execute(
        select(InterviewTranscriptRecord).where(InterviewTranscriptRecord.session_id == session_id)
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if rec is None:
        rec = InterviewTranscriptRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            candidate_session_id=candidate_session_id or sess.candidate_session_id,
            consent_granted=bool(consent_granted),
            consent_timestamp=now,
            source_mode=sess.communication_mode,
            status="pending",
            segments_original=[],
        )
        db.add(rec)
    else:
        rec.consent_granted = bool(consent_granted)
        rec.consent_timestamp = now

    _record_event(
        db,
        session_id=session_id,
        event_type="TRANSCRIPT_CONSENT_UPDATED",
        details={"consent_granted": consent_granted},
    )
    db.commit()
    db.refresh(rec)
    return _to_transcript_response(rec)


def generate_session_transcript(
    db: Session,
    session_id: str,
    *,
    candidate_session_id: Optional[str] = None,
) -> InterviewTranscriptResponse:
    """Build chronological speaker-labeled transcript reusing Phase 5 messages & Phase 10 STT."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = db.execute(
        select(InterviewTranscriptRecord).where(InterviewTranscriptRecord.session_id == session_id)
    ).scalar_one_or_none()
    if rec is None or not rec.consent_granted:
        raise RecordingValidationError(
            "Explicit transcript storage consent is required before generating a transcript."
        )

    messages = db.execute(
        select(InterviewMessageRecord)
        .where(InterviewMessageRecord.session_id == session_id)
        .order_by(asc(InterviewMessageRecord.turn_number))
    ).scalars().all()

    voice_turns = db.execute(
        select(VoiceTurnRecord)
        .where(VoiceTurnRecord.session_id == session_id)
        .order_by(asc(VoiceTurnRecord.created_at))
    ).scalars().all()

    vt_by_question: dict[str, VoiceTurnRecord] = {}
    detected_langs: list[str] = []
    for vt in voice_turns:
        if vt.question_id:
            vt_by_question[vt.question_id] = vt
        if vt.detected_language:
            detected_langs.append(vt.detected_language)

    segments: list[dict] = []
    base_time = sess.started_at or sess.created_at
    for msg in messages:
        speaker = "AI Interviewer" if msg.role == "interviewer" else "Candidate"
        ts_sec: Optional[float] = None
        if base_time and msg.created_at:
            ts_sec = round(max(0.0, (msg.created_at - base_time).total_seconds()), 1)

        uncertain = False
        source = "message"
        if msg.role == "candidate" and msg.question_id and msg.question_id in vt_by_question:
            vt = vt_by_question[msg.question_id]
            source = "stt"
            if vt.transcription_status == "failed" or len(msg.content.split()) < 3:
                uncertain = True

        seg = TranscriptSegment(
            segment_id=msg.id,
            speaker=speaker,  # type: ignore[arg-type]
            text=msg.content,
            turn_number=msg.turn_number,
            question_id=msg.question_id,
            timestamp_seconds=ts_sec,
            created_at=msg.created_at,
            uncertain=uncertain,
            source=source,  # type: ignore[arg-type]
        )
        segments.append(seg.model_dump(mode="json"))

    rec.segments_original = segments
    rec.source_mode = sess.communication_mode
    rec.language = detected_langs[0] if detected_langs else None
    rec.status = "ready"
    rec.error_message = None
    _record_event(
        db,
        session_id=session_id,
        event_type="TRANSCRIPT_GENERATED",
        details={"segment_count": len(segments)},
    )
    db.commit()
    db.refresh(rec)
    return _to_transcript_response(rec)


def get_session_transcript(
    db: Session,
    session_id: str,
    *,
    candidate_session_id: Optional[str] = None,
) -> Optional[InterviewTranscriptResponse]:
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = db.execute(
        select(InterviewTranscriptRecord).where(InterviewTranscriptRecord.session_id == session_id)
    ).scalar_one_or_none()
    if rec is None:
        return None
    return _to_transcript_response(rec)


def update_corrected_transcript(
    db: Session,
    session_id: str,
    *,
    corrected_segments: list[TranscriptSegment],
    candidate_session_id: Optional[str] = None,
) -> InterviewTranscriptResponse:
    """Save candidate-corrected transcript segments while keeping segments_original intact."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = db.execute(
        select(InterviewTranscriptRecord).where(InterviewTranscriptRecord.session_id == session_id)
    ).scalar_one_or_none()
    if rec is None or not rec.consent_granted:
        raise MockSarthiError("No consented transcript found for this session.", status_code=404)

    rec.segments_corrected = [
        s.model_copy(update={"source": "manual_edit"}).model_dump(mode="json")
        for s in corrected_segments
    ]
    _record_event(db, session_id=session_id, event_type="TRANSCRIPT_CORRECTED")
    db.commit()
    db.refresh(rec)
    return _to_transcript_response(rec)


def delete_session_transcript(
    db: Session,
    session_id: str,
    *,
    confirm: bool,
    candidate_session_id: Optional[str] = None,
) -> dict[str, str | bool]:
    """Delete only the transcript record while preserving recordings, evaluations, and history."""
    if not confirm:
        raise RecordingValidationError("Explicit confirmation (confirm=true) is required to delete a transcript.")

    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec = db.execute(
        select(InterviewTranscriptRecord).where(InterviewTranscriptRecord.session_id == session_id)
    ).scalar_one_or_none()
    if rec is None:
        raise MockSarthiError("Transcript not found.", status_code=404)

    db.delete(rec)
    _record_event(db, session_id=session_id, event_type="TRANSCRIPT_DELETED")
    db.commit()
    return {"session_id": session_id, "transcript_deleted": True}
