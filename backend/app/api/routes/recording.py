"""Interview Recording & Transcript Management API Routes (Phase 13)."""

from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.recording import InterviewRecordingRecord, InterviewTranscriptRecord
from backend.app.schemas.recording import (
    InterviewTranscriptResponse,
    RecordingConsentRequest,
    RecordingMetadataResponse,
    RecordingPlaybackAccessResponse,
    RecordingStateUpdateRequest,
    SessionArchiveSummaryResponse,
    StartRecordingRequest,
    TranscriptConsentRequest,
    TranscriptCorrectionRequest,
)
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
)
from backend.app.services.recording.recording_service import (
    delete_recording,
    generate_playback_access,
    list_session_recordings,
    resolve_authorized_stream_file,
    save_recording_consent,
    start_recording_session,
    update_recording_state,
    upload_recording_media,
)
from backend.app.services.recording.transcript_service import (
    delete_session_transcript,
    generate_session_transcript,
    get_session_transcript,
    save_transcript_consent,
    update_corrected_transcript,
)

router = APIRouter(prefix="/api/v1/recordings", tags=["Recording & Transcripts"])


@router.post(
    "/sessions/{session_id}/consent",
    response_model=RecordingMetadataResponse,
    summary="Save explicit candidate recording consent",
)
def set_recording_consent(
    session_id: str,
    request: RecordingConsentRequest,
    db: Session = Depends(get_db),
) -> RecordingMetadataResponse:
    return save_recording_consent(
        db=db,
        session_id=session_id,
        recording_type=request.recording_type,
        consent_granted=request.consent_granted,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/start",
    response_model=RecordingMetadataResponse,
    summary="Start a consented interview recording",
)
def start_recording(
    session_id: str,
    request: StartRecordingRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingMetadataResponse:
    return start_recording_session(
        db=db,
        session_id=session_id,
        recording_type=request.recording_type,
        consent_granted=request.consent_granted,
        settings=settings,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/{recording_id}/state",
    response_model=RecordingMetadataResponse,
    summary="Pause, resume, stop, or mark failed an active recording",
)
def set_recording_state(
    recording_id: str,
    request: RecordingStateUpdateRequest,
    db: Session = Depends(get_db),
) -> RecordingMetadataResponse:
    return update_recording_state(
        db=db,
        recording_id=recording_id,
        target_state=request.target_state,
        duration_seconds=request.duration_seconds,
        error_message=request.error_message,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/{recording_id}/upload",
    response_model=RecordingMetadataResponse,
    summary="Upload recorded audio/video media to private storage",
)
async def upload_recording(
    recording_id: str,
    media: UploadFile = File(...),
    duration_seconds: Optional[float] = Form(default=None),
    candidate_session_id: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingMetadataResponse:
    data = await media.read()
    return upload_recording_media(
        db=db,
        recording_id=recording_id,
        media_bytes=data,
        filename=media.filename,
        content_type=media.content_type,
        duration_seconds=duration_seconds,
        settings=settings,
        candidate_session_id=candidate_session_id,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=list[RecordingMetadataResponse],
    summary="List recordings for an interview session",
)
def get_session_recordings(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[RecordingMetadataResponse]:
    return list_session_recordings(
        db=db,
        session_id=session_id,
        candidate_session_id=candidate_session_id,
    )


@router.post(
    "/{recording_id}/playback-url",
    response_model=RecordingPlaybackAccessResponse,
    summary="Generate an authorized short-lived playback URL",
)
def get_playback_url(
    recording_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RecordingPlaybackAccessResponse:
    return generate_playback_access(
        db=db,
        recording_id=recording_id,
        settings=settings,
        candidate_session_id=candidate_session_id,
    )


@router.get(
    "/{recording_id}/stream",
    summary="Stream private local recording using a valid short-lived signed token",
)
def stream_recording(
    recording_id: str,
    token: str = Query(..., min_length=16),
    expires: int = Query(...),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    path, mime = resolve_authorized_stream_file(
        db=db,
        recording_id=recording_id,
        token=token,
        expires_ts=expires,
        settings=settings,
    )
    return FileResponse(path=str(path), media_type=mime)


@router.delete(
    "/{recording_id}",
    summary="Delete a recording and its stored media file (requires confirm=true)",
)
def remove_recording(
    recording_id: str,
    confirm: bool = Query(default=False),
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    return delete_recording(
        db=db,
        recording_id=recording_id,
        confirm=confirm,
        settings=settings,
        candidate_session_id=candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/transcript/consent",
    response_model=InterviewTranscriptResponse,
    summary="Save separate explicit consent for transcript storage",
)
def set_transcript_consent(
    session_id: str,
    request: TranscriptConsentRequest,
    db: Session = Depends(get_db),
) -> InterviewTranscriptResponse:
    return save_transcript_consent(
        db=db,
        session_id=session_id,
        consent_granted=request.consent_granted,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/transcript/generate",
    response_model=InterviewTranscriptResponse,
    summary="Generate or refresh consented interview transcript",
)
def generate_transcript(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> InterviewTranscriptResponse:
    return generate_session_transcript(
        db=db,
        session_id=session_id,
        candidate_session_id=candidate_session_id,
    )


@router.get(
    "/sessions/{session_id}/transcript",
    response_model=Optional[InterviewTranscriptResponse],
    summary="Retrieve interview transcript",
)
def fetch_transcript(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> Optional[InterviewTranscriptResponse]:
    return get_session_transcript(
        db=db,
        session_id=session_id,
        candidate_session_id=candidate_session_id,
    )


@router.patch(
    "/sessions/{session_id}/transcript",
    response_model=InterviewTranscriptResponse,
    summary="Save corrected transcript text while retaining original transcript",
)
def correct_transcript(
    session_id: str,
    request: TranscriptCorrectionRequest,
    db: Session = Depends(get_db),
) -> InterviewTranscriptResponse:
    return update_corrected_transcript(
        db=db,
        session_id=session_id,
        corrected_segments=request.segments,
        candidate_session_id=request.candidate_session_id,
    )


@router.delete(
    "/sessions/{session_id}/transcript",
    summary="Delete only the interview transcript (requires confirm=true)",
)
def remove_transcript(
    session_id: str,
    confirm: bool = Query(default=False),
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return delete_session_transcript(
        db=db,
        session_id=session_id,
        confirm=confirm,
        candidate_session_id=candidate_session_id,
    )


@router.get(
    "/sessions/{session_id}/summary",
    response_model=SessionArchiveSummaryResponse,
    summary="Get recording, transcript, and evaluation availability summary for history",
)
def get_archive_summary(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> SessionArchiveSummaryResponse:
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    rec_count = (
        db.execute(
            select(func.count(InterviewRecordingRecord.id)).where(
                InterviewRecordingRecord.session_id == session_id,
                InterviewRecordingRecord.recording_state == "SAVED",
            )
        ).scalar()
        or 0
    )
    tr = db.execute(
        select(InterviewTranscriptRecord).where(
            InterviewTranscriptRecord.session_id == session_id,
            InterviewTranscriptRecord.status == "ready",
        )
    ).scalar_one_or_none()
    ev_count = (
        db.execute(
            select(func.count(AnswerEvaluationRecord.id)).where(
                AnswerEvaluationRecord.session_id == session_id,
                AnswerEvaluationRecord.evaluation_status == "completed",
            )
        ).scalar()
        or 0
    )
    return SessionArchiveSummaryResponse(
        session_id=session_id,
        recording_available=int(rec_count) > 0,
        recording_count=int(rec_count),
        transcript_available=tr is not None,
        evaluation_available=int(ev_count) > 0,
    )
