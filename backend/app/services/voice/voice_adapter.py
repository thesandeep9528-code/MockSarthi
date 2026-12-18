"""Voice Interview Adapter & Voice Session Controller (Phase 10)."""

from typing import Optional
import uuid

from openai import OpenAI
from sqlalchemy import asc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    DatabaseConnectionError,
    InterviewStateError,
    MockSarthiError,
)
from backend.app.core.logging import get_logger
from backend.app.models.interview import InterviewMessageRecord
from backend.app.models.voice import VoiceTurnRecord
from backend.app.schemas.interview import SubmitAnswerRequest
from backend.app.schemas.voice import (
    TranscriptionResult,
    VoiceDeliveryMetrics,
    VoiceModeSwitchResponse,
    VoiceSubmitResponse,
    VoiceTTSResponse,
    VoiceTranscribeResponse,
    VoiceTurnMetadataResponse,
)
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
    _record_event,
    get_current_question,
    submit_candidate_answer,
)
from backend.app.services.voice.audio_storage import (
    delete_stored_audio_file,
    save_consented_audio,
    validate_audio_payload,
)
from backend.app.services.voice.stt_service import transcribe_audio
from backend.app.services.voice.tts_service import synthesize_speech

logger = get_logger("services.voice.adapter")


def transcribe_candidate_audio(
    db: Session,
    session_id: str,
    audio_bytes: bytes,
    settings: Settings,
    *,
    filename: Optional[str] = None,
    content_type: Optional[str] = None,
    explicit_format: Optional[str] = None,
    duration_seconds: Optional[float] = None,
    language: Optional[str] = None,
    consent_retain_audio: Optional[bool] = None,
    idempotency_key: Optional[str] = None,
    candidate_session_id: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> VoiceTranscribeResponse:
    """Validate audio, run STT, optionally retain consented audio, and persist VoiceTurnRecord."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    if record.status != "IN_PROGRESS":
        raise InterviewStateError(
            f"Cannot record voice answer when interview status is '{record.status}'."
        )

    if idempotency_key:
        existing = db.execute(
            select(VoiceTurnRecord).where(
                VoiceTurnRecord.session_id == session_id,
                VoiceTurnRecord.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None and existing.transcription_status == "completed":
            metrics = (
                VoiceDeliveryMetrics.model_validate(existing.delivery_metrics)
                if existing.delivery_metrics
                else None
            )
            return VoiceTranscribeResponse(
                voice_turn_id=existing.id,
                session_id=session_id,
                turn_state="IDLE",
                transcription=TranscriptionResult(
                    transcript=existing.transcript_raw or "",
                    detected_language=existing.detected_language,
                    duration_seconds=existing.audio_duration_seconds,
                    stt_model=existing.stt_model or settings.stt_model,
                    stt_latency_ms=existing.stt_latency_ms or 0.0,
                    needs_review=len((existing.transcript_raw or "").split()) < 3,
                    delivery_metrics=metrics,
                ),
                audio_consent_granted=existing.audio_consent_granted,
                audio_retained=existing.audio_retained,
                audio_storage_ref=existing.audio_storage_ref,
            )

    audio_format = validate_audio_payload(
        audio_bytes,
        settings,
        filename=filename,
        content_type=content_type,
        explicit_format=explicit_format,
        duration_seconds=duration_seconds,
    )

    active_q = get_current_question(db, session_id)
    consent = settings.voice_retain_audio_default if consent_retain_audio is None else bool(consent_retain_audio)
    storage_ref = save_consented_audio(
        audio_bytes,
        session_id=session_id,
        audio_format=audio_format,
        settings=settings,
        consent_granted=consent,
    )

    voice_turn_id = str(uuid.uuid4())
    vt = VoiceTurnRecord(
        id=voice_turn_id,
        session_id=session_id,
        question_id=active_q.id,
        turn_state="TRANSCRIBING",
        communication_mode="voice",
        audio_consent_granted=consent,
        audio_retained=bool(storage_ref),
        audio_storage_ref=storage_ref,
        audio_format=audio_format,
        audio_size_bytes=len(audio_bytes),
        audio_duration_seconds=duration_seconds,
        language_preference=language,
        transcription_status="pending",
        tts_status="pending",
        idempotency_key=idempotency_key,
    )
    db.add(vt)
    db.commit()

    try:
        stt_result = transcribe_audio(
            audio_bytes,
            audio_format,
            settings,
            language=language,
            duration_hint_seconds=duration_seconds,
            openai_client=openai_client,
        )
    except MockSarthiError as exc:
        vt.turn_state = "ERROR"
        vt.transcription_status = "failed"
        vt.error_status = exc.message
        db.commit()
        raise

    vt.turn_state = "IDLE"
    vt.transcription_status = "completed"
    vt.transcript_raw = stt_result.transcript
    vt.transcript_final = stt_result.transcript
    vt.detected_language = stt_result.detected_language
    vt.audio_duration_seconds = stt_result.duration_seconds
    vt.stt_model = stt_result.stt_model
    vt.stt_latency_ms = stt_result.stt_latency_ms
    vt.delivery_metrics = stt_result.delivery_metrics.model_dump() if stt_result.delivery_metrics else None
    db.commit()
    db.refresh(vt)

    return VoiceTranscribeResponse(
        voice_turn_id=vt.id,
        session_id=session_id,
        turn_state="IDLE",
        transcription=stt_result,
        audio_consent_granted=vt.audio_consent_granted,
        audio_retained=vt.audio_retained,
        audio_storage_ref=vt.audio_storage_ref,
    )


def submit_voice_turn(
    db: Session,
    session_id: str,
    question_id: str,
    transcript_text: str,
    settings: Settings,
    *,
    voice_turn_id: Optional[str] = None,
    generate_tts: bool = True,
    candidate_session_id: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> VoiceSubmitResponse:
    """Submit transcribed voice answer to the Shared AI Interview Engine and synthesize TTS response."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)

    vt: Optional[VoiceTurnRecord] = None
    if voice_turn_id:
        vt = db.get(VoiceTurnRecord, voice_turn_id)
        if vt is None or vt.session_id != session_id:
            raise MockSarthiError("Voice turn record not found for this session.", status_code=404)
        if vt.answer_id is not None:
            raise InterviewStateError(
                "This voice recording has already been submitted. Duplicate submission prevented."
            )
    else:
        vt = VoiceTurnRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            question_id=question_id,
            turn_state="AI_THINKING",
            communication_mode="voice",
            audio_consent_granted=False,
            audio_retained=False,
            transcript_raw=transcript_text,
            transcript_final=transcript_text,
            transcription_status="completed",
            tts_status="pending",
        )
        db.add(vt)
        db.flush()

    vt.turn_state = "AI_THINKING"
    vt.transcript_final = transcript_text.strip()
    db.commit()

    # Delegate answer processing, evaluation, adaptive difficulty, and follow-up to Phase 5-8 controller
    interview_turn = submit_candidate_answer(
        db=db,
        session_id=session_id,
        request=SubmitAnswerRequest(
            question_id=question_id,
            answer_text=vt.transcript_final,
            input_source="voice",
        ),
        settings=settings,
        openai_client=openai_client,
    )

    if interview_turn.submitted_answer:
        vt.answer_id = interview_turn.submitted_answer.id

    tts_status = "skipped"
    tts_audio_base64: Optional[str] = None
    tts_audio_format = "mp3"
    tts_model: Optional[str] = None
    tts_voice: Optional[str] = None
    tts_latency_ms: Optional[float] = None
    tts_error: Optional[str] = None

    if generate_tts:
        vt.turn_state = "SPEAKING"
        try:
            tts_res = synthesize_speech(
                interview_turn.interviewer_utterance.text,
                settings,
                openai_client=openai_client,
            )
            tts_status = "completed"
            tts_audio_base64 = tts_res.audio_base64
            tts_audio_format = tts_res.audio_format
            tts_model = tts_res.tts_model
            tts_voice = tts_res.tts_voice
            tts_latency_ms = tts_res.tts_latency_ms
        except MockSarthiError as exc:
            # Never lose a submitted answer if TTS fails
            logger.warning("TTS failed for session=%s (answer preserved): %s", session_id, exc.message)
            tts_status = "failed"
            tts_error = exc.message
            vt.error_status = exc.message

    vt.tts_status = tts_status
    vt.tts_model = tts_model
    vt.tts_voice = tts_voice
    vt.tts_latency_ms = tts_latency_ms
    vt.turn_state = "IDLE"
    db.commit()
    db.refresh(vt)

    metrics = (
        VoiceDeliveryMetrics.model_validate(vt.delivery_metrics)
        if vt.delivery_metrics
        else None
    )

    return VoiceSubmitResponse(
        voice_turn_id=vt.id,
        turn_state="IDLE",
        interview_turn=interview_turn,
        tts_status=tts_status,  # type: ignore[arg-type]
        tts_audio_base64=tts_audio_base64,
        tts_audio_format=tts_audio_format,
        tts_model=tts_model,
        tts_voice=tts_voice,
        tts_latency_ms=tts_latency_ms,
        tts_error=tts_error,
        delivery_metrics=metrics,
    )


def synthesize_latest_interviewer_message(
    db: Session,
    session_id: str,
    settings: Settings,
    *,
    text_override: Optional[str] = None,
    candidate_session_id: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> VoiceTTSResponse:
    """Generate or replay TTS audio for the latest interviewer message in a session."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)

    target_text = (text_override or "").strip()
    if not target_text:
        latest = db.execute(
            select(InterviewMessageRecord)
            .where(
                InterviewMessageRecord.session_id == session_id,
                InterviewMessageRecord.role == "interviewer",
            )
            .order_by(InterviewMessageRecord.turn_number.desc())
            .limit(1)
        ).scalar_one_or_none()
        if latest is None:
            raise MockSarthiError("No interviewer message found to speak.", status_code=404)
        target_text = latest.content

    try:
        tts_res = synthesize_speech(target_text, settings, openai_client=openai_client)
        return VoiceTTSResponse(
            session_id=session_id,
            text=target_text,
            tts_status="completed",
            tts_audio_base64=tts_res.audio_base64,
            tts_audio_format=tts_res.audio_format,
            tts_model=tts_res.tts_model,
            tts_voice=tts_res.tts_voice,
            tts_latency_ms=tts_res.tts_latency_ms,
        )
    except MockSarthiError as exc:
        return VoiceTTSResponse(
            session_id=session_id,
            text=target_text,
            tts_status="failed",
            tts_error=exc.message,
        )


def switch_communication_mode(
    db: Session,
    session_id: str,
    target_mode: str,
    *,
    candidate_session_id: Optional[str] = None,
) -> VoiceModeSwitchResponse:
    """Switch active session between text and voice while preserving all interview state."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    if record.status in {"COMPLETED", "CANCELLED"}:
        raise InterviewStateError(
            f"Cannot switch communication mode when interview status is '{record.status}'."
        )

    previous_mode = record.communication_mode
    if previous_mode != target_mode:
        try:
            record.communication_mode = target_mode
            _record_event(
                db,
                session_id=record.id,
                event_type="COMMUNICATION_MODE_SWITCHED",
                details={"from": previous_mode, "to": target_mode},
            )
            db.commit()
            db.refresh(record)
        except SQLAlchemyError as exc:
            db.rollback()
            raise DatabaseConnectionError("Failed to switch communication mode.") from exc

    return VoiceModeSwitchResponse(
        session_id=record.id,
        previous_mode=previous_mode,
        current_mode=record.communication_mode,
        status=record.status,
    )


def get_session_voice_turns(
    db: Session,
    session_id: str,
    *,
    candidate_session_id: Optional[str] = None,
) -> list[VoiceTurnMetadataResponse]:
    """Return persisted voice turn metadata for an interview session."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)

    rows = db.execute(
        select(VoiceTurnRecord)
        .where(VoiceTurnRecord.session_id == session_id)
        .order_by(asc(VoiceTurnRecord.created_at))
    ).scalars().all()

    return [
        VoiceTurnMetadataResponse(
            id=r.id,
            session_id=r.session_id,
            question_id=r.question_id,
            answer_id=r.answer_id,
            turn_state=r.turn_state,
            communication_mode=r.communication_mode,
            audio_consent_granted=r.audio_consent_granted,
            audio_retained=r.audio_retained,
            audio_storage_ref=r.audio_storage_ref,
            audio_format=r.audio_format,
            audio_size_bytes=r.audio_size_bytes,
            audio_duration_seconds=r.audio_duration_seconds,
            detected_language=r.detected_language,
            transcript_raw=r.transcript_raw,
            transcript_final=r.transcript_final,
            transcription_status=r.transcription_status,
            stt_model=r.stt_model,
            stt_latency_ms=r.stt_latency_ms,
            tts_status=r.tts_status,
            tts_model=r.tts_model,
            tts_voice=r.tts_voice,
            tts_latency_ms=r.tts_latency_ms,
            delivery_metrics=(
                VoiceDeliveryMetrics.model_validate(r.delivery_metrics)
                if r.delivery_metrics
                else None
            ),
            error_status=r.error_status,
            created_at=r.created_at,
        )
        for r in rows
    ]


def delete_voice_audio(
    db: Session,
    voice_turn_id: str,
    *,
    candidate_session_id: Optional[str] = None,
) -> dict[str, str | bool]:
    """Delete retained raw audio for a voice turn while preserving transcript & evaluation."""
    vt = db.get(VoiceTurnRecord, voice_turn_id)
    if vt is None:
        raise MockSarthiError("Voice turn not found.", status_code=404)
    record = _get_session_or_404(db, vt.session_id)
    _assert_session_ownership(record, candidate_session_id)

    deleted = delete_stored_audio_file(vt.audio_storage_ref)
    vt.audio_retained = False
    vt.audio_storage_ref = None
    db.commit()
    return {"voice_turn_id": vt.id, "audio_deleted": deleted, "audio_retained": False}
