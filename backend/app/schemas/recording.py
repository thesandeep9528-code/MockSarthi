"""Pydantic schemas for Interview Recording & Transcript Management (Phase 13)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

RecordingType = Literal["audio", "video_audio"]
RecordingState = Literal[
    "NOT_STARTED",
    "CONSENT_PENDING",
    "RECORDING",
    "PAUSED",
    "STOPPING",
    "UPLOADING",
    "SAVED",
    "FAILED",
]


class RecordingConsentRequest(BaseModel):
    """Explicit candidate consent decision for media recording (separate from transcript consent)."""

    recording_type: RecordingType
    consent_granted: bool
    candidate_session_id: Optional[str] = None


class StartRecordingRequest(BaseModel):
    """Start a consented recording for an active interview session."""

    recording_type: RecordingType
    consent_granted: bool = False
    candidate_session_id: Optional[str] = None


class RecordingStateUpdateRequest(BaseModel):
    """Transition recording state (PAUSED, RECORDING, STOPPING, FAILED)."""

    target_state: Literal["RECORDING", "PAUSED", "STOPPING", "FAILED"]
    duration_seconds: Optional[float] = Field(default=None, ge=0.0)
    error_message: Optional[str] = None
    candidate_session_id: Optional[str] = None


class RecordingMetadataResponse(BaseModel):
    """Public recording metadata (never exposes internal server filesystem paths or credentials)."""

    id: str
    session_id: str
    recording_type: RecordingType
    recording_state: RecordingState
    consent_granted: bool
    consent_timestamp: Optional[datetime] = None
    storage_provider: str
    file_format: Optional[str] = None
    file_size_bytes: Optional[int] = None
    duration_seconds: Optional[float] = None
    upload_status: str
    processing_status: str
    error_message: Optional[str] = None
    started_at: Optional[datetime] = None
    stopped_at: Optional[datetime] = None
    created_at: datetime


class RecordingPlaybackAccessResponse(BaseModel):
    """Authorized short-lived signed playback URL for a saved recording."""

    recording_id: str
    session_id: str
    recording_type: RecordingType
    file_format: str
    playback_url: str
    expires_at: datetime


class TranscriptConsentRequest(BaseModel):
    """Explicit candidate consent for generating and storing an interview transcript."""

    consent_granted: bool
    candidate_session_id: Optional[str] = None


class TranscriptSegment(BaseModel):
    """Single chronological speaker-labeled transcript entry."""

    segment_id: str
    speaker: Literal["AI Interviewer", "Candidate"]
    text: str
    turn_number: int = Field(ge=1)
    question_id: Optional[str] = None
    answer_id: Optional[str] = None
    timestamp_seconds: Optional[float] = Field(default=None, ge=0.0)
    created_at: Optional[datetime] = None
    uncertain: bool = False
    source: Literal["message", "stt", "manual_edit"] = "message"


class TranscriptCorrectionRequest(BaseModel):
    """Candidate correction of transcript segments (preserves original STT/message text separately)."""

    segments: list[TranscriptSegment]
    candidate_session_id: Optional[str] = None


class InterviewTranscriptResponse(BaseModel):
    """Full transcript response with original and corrected segments."""

    id: str
    session_id: str
    consent_granted: bool
    consent_timestamp: Optional[datetime] = None
    source_mode: str
    language: Optional[str] = None
    status: str
    segments_original: list[TranscriptSegment] = Field(default_factory=list)
    segments_corrected: Optional[list[TranscriptSegment]] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class SessionArchiveSummaryResponse(BaseModel):
    """Summary of recording, transcript, and evaluation availability for interview history."""

    session_id: str
    recording_available: bool = False
    recording_count: int = 0
    transcript_available: bool = False
    evaluation_available: bool = False
