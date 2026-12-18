"""Pydantic schemas for Real-Time Voice Interview Mode (Phase 10)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.app.schemas.interview import InterviewTurnResponse

VoiceState = Literal[
    "IDLE",
    "LISTENING",
    "PROCESSING",
    "TRANSCRIBING",
    "AI_THINKING",
    "SPEAKING",
    "PAUSED",
    "ERROR",
]


class VoiceDeliveryMetrics(BaseModel):
    """Objective, non-judgmental voice delivery measurements (separate from technical scoring)."""

    word_count: int = Field(ge=0)
    duration_seconds: Optional[float] = Field(default=None, ge=0.0)
    speaking_pace_wpm: Optional[float] = Field(default=None, ge=0.0)
    filler_word_count: Optional[int] = Field(default=None, ge=0)
    filler_word_rate_per_min: Optional[float] = Field(default=None, ge=0.0)
    long_pause_count: Optional[int] = Field(default=None, ge=0)
    measurement_note: str = (
        "Objective speech rate and filler-word counts only; does not judge accent, emotion, or technical correctness."
    )


class TranscriptionResult(BaseModel):
    """Validated Speech-to-Text output."""

    transcript: str
    detected_language: Optional[str] = None
    duration_seconds: Optional[float] = Field(default=None, ge=0.0)
    stt_model: str
    stt_latency_ms: float = Field(ge=0.0)
    needs_review: bool = False
    delivery_metrics: Optional[VoiceDeliveryMetrics] = None


class TTSResult(BaseModel):
    """Generated Text-to-Speech audio metadata and base64 payload."""

    audio_base64: str
    audio_format: str = "mp3"
    tts_model: str
    tts_voice: str
    tts_latency_ms: float = Field(ge=0.0)


class VoiceTranscribeResponse(BaseModel):
    """Response after transcribing candidate speech (allows candidate review before final submit)."""

    voice_turn_id: str
    session_id: str
    turn_state: VoiceState
    transcription: TranscriptionResult
    audio_consent_granted: bool = False
    audio_retained: bool = False
    audio_storage_ref: Optional[str] = None


class VoiceSubmitTranscriptRequest(BaseModel):
    """Submit a previously transcribed (and optionally candidate-edited) voice turn."""

    voice_turn_id: Optional[str] = None
    question_id: str = Field(..., min_length=1)
    transcript_text: str = Field(..., min_length=1)
    candidate_session_id: Optional[str] = None
    generate_tts: bool = True


class VoiceSubmitResponse(BaseModel):
    """Complete voice turn result combining Shared Interview Engine turn + interviewer TTS audio."""

    voice_turn_id: str
    turn_state: VoiceState
    interview_turn: InterviewTurnResponse
    tts_status: Literal["completed", "failed", "skipped"] = "completed"
    tts_audio_base64: Optional[str] = None
    tts_audio_format: str = "mp3"
    tts_model: Optional[str] = None
    tts_voice: Optional[str] = None
    tts_latency_ms: Optional[float] = None
    tts_error: Optional[str] = None
    delivery_metrics: Optional[VoiceDeliveryMetrics] = None


class VoiceTTSRequest(BaseModel):
    """Request to synthesize or replay the latest interviewer message."""

    text: Optional[str] = None
    candidate_session_id: Optional[str] = None


class VoiceTTSResponse(BaseModel):
    """Standalone TTS audio response for question playback or replay."""

    session_id: str
    text: str
    tts_status: Literal["completed", "failed"] = "completed"
    tts_audio_base64: Optional[str] = None
    tts_audio_format: str = "mp3"
    tts_model: Optional[str] = None
    tts_voice: Optional[str] = None
    tts_latency_ms: Optional[float] = None
    tts_error: Optional[str] = None


class VoiceModeSwitchRequest(BaseModel):
    """Switch active session between text, voice, and video without resetting interview state."""

    target_mode: Literal["text", "voice", "video"]
    candidate_session_id: Optional[str] = None


class VoiceModeSwitchResponse(BaseModel):
    """Confirmation of communication mode switch."""

    session_id: str
    previous_mode: str
    current_mode: str
    status: str


class VoiceTurnMetadataResponse(BaseModel):
    """Persisted voice turn metadata (never exposes raw audio bytes)."""

    id: str
    session_id: str
    question_id: Optional[str] = None
    answer_id: Optional[str] = None
    turn_state: str
    communication_mode: str
    audio_consent_granted: bool
    audio_retained: bool
    audio_storage_ref: Optional[str] = None
    audio_format: Optional[str] = None
    audio_size_bytes: Optional[int] = None
    audio_duration_seconds: Optional[float] = None
    detected_language: Optional[str] = None
    transcript_raw: Optional[str] = None
    transcript_final: Optional[str] = None
    transcription_status: str
    stt_model: Optional[str] = None
    stt_latency_ms: Optional[float] = None
    tts_status: str
    tts_model: Optional[str] = None
    tts_voice: Optional[str] = None
    tts_latency_ms: Optional[float] = None
    delivery_metrics: Optional[VoiceDeliveryMetrics] = None
    error_status: Optional[str] = None
    created_at: datetime
