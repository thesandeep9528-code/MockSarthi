"""Pydantic schemas for Multi-Round Company Hiring Simulation."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.app.schemas.interview import (
    CommunicationMode,
    FeedbackMode,
    InterviewSessionResponse,
    InterviewTurnResponse,
)

DriveStatus = Literal["CREATED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
RoundStatus = Literal["LOCKED", "READY", "IN_PROGRESS", "COMPLETED", "FAILED"]


class CreateHiringDriveRequest(BaseModel):
    """Configuration payload to initialize a 5-round company hiring simulation."""

    resume_id: str = Field(min_length=1, max_length=36)
    jd_analysis_id: Optional[str] = Field(default=None, max_length=36)
    company_name: str = Field(default="Target Tech Co.", min_length=1, max_length=200)
    target_role: str = Field(default="GenAI Software Engineer", min_length=1, max_length=200)
    communication_mode: CommunicationMode = Field(default="text")
    interview_rounds_mode: Optional[CommunicationMode] = Field(
        default=None,
        description="Optional mode override for Rounds 2-5 (e.g., video call while Round 1 OA stays text).",
    )
    difficulty: Literal["Easy", "Medium", "Hard", "Adaptive"] = Field(default="Adaptive")
    feedback_mode: FeedbackMode = Field(default="simulation")
    enable_followups: bool = Field(default=True)
    questions_per_round: int = Field(default=3, ge=1, le=6)
    candidate_session_id: str = Field(min_length=1, max_length=128)


class HiringRoundView(BaseModel):
    """Single round state and result summary."""

    id: str
    round_number: int
    round_name: str
    round_category: str
    round_focus: str
    communication_mode: str
    question_count: int
    duration_minutes: int
    question_set_id: Optional[str] = None
    interview_session_id: Optional[str] = None
    status: RoundStatus
    round_score: Optional[float] = None
    round_passed: Optional[bool] = None
    summary: Optional[str] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class HiringDriveResponse(BaseModel):
    """Full 5-round hiring drive status."""

    id: str
    candidate_session_id: str
    resume_id: str
    jd_analysis_id: Optional[str] = None
    company_name: str
    target_role: str
    communication_mode: str
    difficulty: str
    feedback_mode: str
    enable_followups: bool
    status: DriveStatus
    current_round_number: int
    overall_score: Optional[float] = None
    hiring_decision: str
    rounds: list[HiringRoundView] = Field(default_factory=list)
    created_at: datetime
    completed_at: Optional[datetime] = None


class StartRoundResponse(BaseModel):
    """Response returned when a round is started via the shared interview engine."""

    drive: HiringDriveResponse
    round: HiringRoundView
    session: InterviewSessionResponse
    initial_turn: Optional[InterviewTurnResponse] = None


class AdvanceRoundResponse(BaseModel):
    """Response after syncing a completed round and unlocking the next round."""

    drive: HiringDriveResponse
    completed_round: HiringRoundView
    next_round: Optional[HiringRoundView] = None
    message: str


class HiringDriveReportResponse(BaseModel):
    """Aggregated round-wise and overall hiring simulation report."""

    drive_id: str
    company_name: str
    target_role: str
    status: DriveStatus
    completed_rounds: int
    total_rounds: int
    overall_score: Optional[float] = None
    hiring_decision: str
    rounds: list[HiringRoundView] = Field(default_factory=list)
    disclaimer: str = (
        "Internal practice simulation report only; does not represent an official company hiring outcome."
    )
