"""Voice Interview Mode REST and WebSocket API routes (Phase 10)."""

import base64
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.core.logging import get_logger
from backend.app.database.session import get_db, get_session_factory
from backend.app.schemas.voice import (
    VoiceModeSwitchRequest,
    VoiceModeSwitchResponse,
    VoiceSubmitResponse,
    VoiceSubmitTranscriptRequest,
    VoiceTTSRequest,
    VoiceTTSResponse,
    VoiceTranscribeResponse,
    VoiceTurnMetadataResponse,
)
from backend.app.services.voice.voice_adapter import (
    delete_voice_audio,
    get_session_voice_turns,
    submit_voice_turn,
    switch_communication_mode,
    synthesize_latest_interviewer_message,
    transcribe_candidate_audio,
)

logger = get_logger("api.routes.voice")
router = APIRouter(prefix="/api/v1/voice", tags=["Voice Interview Mode"])


@router.post(
    "/sessions/{session_id}/transcribe",
    response_model=VoiceTranscribeResponse,
    summary="Transcribe recorded candidate speech (supports English and Hinglish)",
)
async def transcribe_voice(
    session_id: str,
    audio: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    duration_seconds: Optional[float] = Form(default=None),
    consent_retain_audio: Optional[bool] = Form(default=None),
    idempotency_key: Optional[str] = Form(default=None),
    candidate_session_id: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceTranscribeResponse:
    audio_bytes = await audio.read()
    return transcribe_candidate_audio(
        db=db,
        session_id=session_id,
        audio_bytes=audio_bytes,
        settings=settings,
        filename=audio.filename,
        content_type=audio.content_type,
        duration_seconds=duration_seconds,
        language=language,
        consent_retain_audio=consent_retain_audio,
        idempotency_key=idempotency_key,
        candidate_session_id=candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/submit",
    response_model=VoiceSubmitResponse,
    summary="Submit reviewed voice transcript through Shared Interview Engine and return TTS",
)
def submit_voice(
    session_id: str,
    request: VoiceSubmitTranscriptRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceSubmitResponse:
    return submit_voice_turn(
        db=db,
        session_id=session_id,
        question_id=request.question_id,
        transcript_text=request.transcript_text,
        settings=settings,
        voice_turn_id=request.voice_turn_id,
        generate_tts=request.generate_tts,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/tts",
    response_model=VoiceTTSResponse,
    summary="Generate or replay TTS audio for the latest interviewer message",
)
def speak_interviewer_message(
    session_id: str,
    request: VoiceTTSRequest = VoiceTTSRequest(),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> VoiceTTSResponse:
    return synthesize_latest_interviewer_message(
        db=db,
        session_id=session_id,
        settings=settings,
        text_override=request.text,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/sessions/{session_id}/mode",
    response_model=VoiceModeSwitchResponse,
    summary="Switch active interview session between text and voice modes",
)
def switch_mode(
    session_id: str,
    request: VoiceModeSwitchRequest,
    db: Session = Depends(get_db),
) -> VoiceModeSwitchResponse:
    return switch_communication_mode(
        db=db,
        session_id=session_id,
        target_mode=request.target_mode,
        candidate_session_id=request.candidate_session_id,
    )


@router.get(
    "/sessions/{session_id}/turns",
    response_model=list[VoiceTurnMetadataResponse],
    summary="Get voice turn metadata and delivery metrics for a session",
)
def list_voice_turns(
    session_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[VoiceTurnMetadataResponse]:
    return get_session_voice_turns(
        db=db,
        session_id=session_id,
        candidate_session_id=candidate_session_id,
    )


@router.delete(
    "/turns/{voice_turn_id}/audio",
    summary="Delete any retained raw audio file for privacy compliance",
)
def delete_turn_audio(
    voice_turn_id: str,
    candidate_session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    return delete_voice_audio(
        db=db,
        voice_turn_id=voice_turn_id,
        candidate_session_id=candidate_session_id,
    )


@router.websocket("/ws/{session_id}")
async def voice_websocket_transport(websocket: WebSocket, session_id: str) -> None:
    """Reusable chunked-audio WebSocket transport for Voice (and future Video) interviews."""
    await websocket.accept()
    settings = get_settings()
    audio_chunks: list[bytes] = []
    buffered_bytes = 0
    max_bytes = settings.voice_max_audio_mb * 1024 * 1024
    audio_meta: dict[str, Any] = {}

    try:
        while True:
            payload = await websocket.receive_json()
            msg_type = payload.get("type")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue

            if msg_type == "start_audio":
                audio_chunks.clear()
                buffered_bytes = 0
                audio_meta = {
                    "format": payload.get("format", "webm"),
                    "language": payload.get("language"),
                    "consent_retain_audio": payload.get("consent_retain_audio"),
                    "idempotency_key": payload.get("idempotency_key"),
                    "candidate_session_id": payload.get("candidate_session_id"),
                }
                await websocket.send_json({"type": "state", "state": "LISTENING"})

            elif msg_type == "audio_chunk":
                b64 = payload.get("data", "")
                if b64:
                    try:
                        chunk = base64.b64decode(b64, validate=True)
                    except Exception:
                        await websocket.send_json(
                            {"type": "error", "state": "ERROR", "detail": "Invalid base64 audio chunk."}
                        )
                        continue
                    buffered_bytes += len(chunk)
                    if buffered_bytes > max_bytes:
                        audio_chunks.clear()
                        buffered_bytes = 0
                        await websocket.send_json(
                            {
                                "type": "error",
                                "state": "ERROR",
                                "detail": f"Audio stream exceeds maximum limit of {settings.voice_max_audio_mb} MB.",
                            }
                        )
                        continue
                    audio_chunks.append(chunk)

            elif msg_type == "end_audio":
                await websocket.send_json({"type": "state", "state": "TRANSCRIBING"})
                raw_bytes = b"".join(audio_chunks)
                audio_chunks.clear()
                buffered_bytes = 0
                duration_s = payload.get("duration_seconds")
                db = get_session_factory()()
                try:
                    t_res = transcribe_candidate_audio(
                        db=db,
                        session_id=session_id,
                        audio_bytes=raw_bytes,
                        settings=settings,
                        explicit_format=audio_meta.get("format", "webm"),
                        duration_seconds=duration_s,
                        language=audio_meta.get("language"),
                        consent_retain_audio=audio_meta.get("consent_retain_audio"),
                        idempotency_key=audio_meta.get("idempotency_key"),
                        candidate_session_id=audio_meta.get("candidate_session_id"),
                    )
                    await websocket.send_json(
                        {"type": "transcription", "data": t_res.model_dump(mode="json")}
                    )
                except MockSarthiError as exc:
                    await websocket.send_json(
                        {"type": "error", "state": "ERROR", "detail": exc.message}
                    )
                finally:
                    db.close()

            elif msg_type == "submit_transcript":
                q_id = payload.get("question_id")
                t_text = (payload.get("transcript_text") or "").strip()
                if not q_id or not t_text:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "state": "ERROR",
                            "detail": "question_id and non-empty transcript_text are required.",
                        }
                    )
                    continue
                await websocket.send_json({"type": "state", "state": "AI_THINKING"})
                db = get_session_factory()()
                try:
                    s_res = submit_voice_turn(
                        db=db,
                        session_id=session_id,
                        question_id=q_id,
                        transcript_text=t_text,
                        settings=settings,
                        voice_turn_id=payload.get("voice_turn_id"),
                        generate_tts=payload.get("generate_tts", True),
                        candidate_session_id=payload.get("candidate_session_id"),
                    )
                    await websocket.send_json(
                        {"type": "turn_result", "data": s_res.model_dump(mode="json")}
                    )
                except MockSarthiError as exc:
                    await websocket.send_json(
                        {"type": "error", "state": "ERROR", "detail": exc.message}
                    )
                finally:
                    db.close()

            else:
                await websocket.send_json(
                    {"type": "error", "state": "ERROR", "detail": f"Unknown message type: {msg_type}"}
                )
    except WebSocketDisconnect:
        logger.info("Voice WebSocket disconnected for session=%s", session_id)
