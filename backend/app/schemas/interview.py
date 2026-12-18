"""Pydantic schemas for the Shared AI Interview Engine (Phase 5)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from backend.app.schemas.adaptive import AdaptiveDecisionResponse
from backend.app.schemas.evaluation import AnswerEvaluationResponse
from backend.app.schemas.followup import FollowUpCandidateView
from backend.app.schemas.question import CandidateQuestionView

SessionStatus = Literal["CREATED", "IN_PROGRESS", "PAUSED", "COMPLETED", "CANCELLED"]
CommunicationMode = Literal["text", "voice", "video"]
MessageRole = Literal["interviewer", "candidate", "system"]


class CreateInterviewSessionRequest(BaseModel):
    """Request to create a new interview session from a generated Phase 4 question set."""

    question_set_id: str = Field(description="UUID of the saved Phase 4 question set.")
    communication_mode: CommunicationMode = Field(
        default="text",
        description="Transport mode metadata (text, voice, or video).",
    )
    candidate_session_id: Optional[str] = Field(
        default=None,
        description="Optional client/candidate identifier.",
    )
    enable_followups: bool = Field(
        default=True,
        description="Whether contextual follow-up questions are enabled for this session.",
    )


class SubmitAnswerRequest(BaseModel):
    """Transport-independent candidate answer payload (keyboard, voice STT, or video STT)."""

    question_id: str = Field(description="UUID of the currently active issued question.")
    answer_text: str = Field(description="Normalized candidate answer text.")
    input_source: CommunicationMode = Field(
        default="text",
        description="Origin of the normalized text (text, voice, or video).",
    )


class EndInterviewRequest(BaseModel):
    """Request to end or cancel an interview session."""

    cancel: bool = Field(
        default=False,
        description="If true, transitions to CANCELLED; otherwise COMPLETED.",
    )
    reason: Optional[str] = Field(default=None, max_length=500)


class LLMInterviewerTurnOutput(BaseModel):
    """Structured LLM output for natural interviewer communication (never controls DB state)."""

    acknowledgement: Optional[str] = Field(
        default=None,
        description="Brief, natural acknowledgement of the candidate's previous answer (no scoring).",
    )
    interviewer_message: str = Field(
        description="Complete natural message to deliver to the candidate for this turn."
    )


class InterviewerUtterance(BaseModel):
    """Normalized interviewer response consumable by text, TTS, or video avatar layers."""

    text: str
    utterance_type: Literal["introduction", "question_transition", "closing", "system_notice"]
    question_id: Optional[str] = None
    turn_number: Optional[int] = None
    communication_mode: CommunicationMode
    tts_ready: bool = True


class InterviewProgressResponse(BaseModel):
    """Deterministic interview progress summary."""

    session_id: str
    status: SessionStatus
    current_question_position: int
    total_questions: int
    answered_questions: int
    remaining_questions: int
    completion_percentage: float
    duration_minutes: int


class InterviewMessageResponse(BaseModel):
    """Ordered conversation message item."""

    id: str
    session_id: str
    question_id: Optional[str] = None
    role: MessageRole
    content: str
    turn_number: int
    created_at: datetime


class InterviewAnswerResponse(BaseModel):
    """Submitted answer metadata."""

    id: str
    session_id: str
    question_id: str
    answer_content: str
    submission_status: str
    submitted_at: datetime


class InterviewSessionResponse(BaseModel):
    """Full interview session state and configuration."""

    id: str
    candidate_session_id: Optional[str] = None
    question_set_id: str
    resume_id: str
    jd_analysis_id: Optional[str] = None
    target_role: str
    category: str
    difficulty: str
    communication_mode: CommunicationMode
    status: SessionStatus
    current_question_position: int
    total_questions: int
    duration_minutes: int
    total_tokens: int
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime


class InterviewTurnResponse(BaseModel):
    """Response returned on start_interview or submit_answer."""

    session: InterviewSessionResponse
    interviewer_utterance: InterviewerUtterance
    active_question: Optional[CandidateQuestionView] = None
    progress: InterviewProgressResponse
    submitted_answer: Optional[InterviewAnswerResponse] = None
    evaluation: Optional[AnswerEvaluationResponse] = None
    adaptive_decision: Optional[AdaptiveDecisionResponse] = None
    followup_question: Optional[FollowUpCandidateView] = None
    llm_tokens_used: Optional[int] = None
    llm_latency_ms: Optional[float] = None
