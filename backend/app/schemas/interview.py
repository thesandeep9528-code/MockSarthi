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
FeedbackMode = Literal["simulation", "practice"]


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
    feedback_mode: FeedbackMode = Field(
        default="simulation",
        description="simulation = hide detailed scores/ideal answer until final report; practice = show after each answer.",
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


class InterviewTimerResponse(BaseModel):
    """Server-authoritative interview timing state."""

    session_id: str
    status: SessionStatus
    duration_minutes: int
    elapsed_seconds: int = Field(ge=0)
    remaining_seconds: int = Field(ge=0)
    is_expired: bool = False
    server_timestamp: datetime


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
    total_followups_asked: int = 0
    elapsed_seconds: int = 0
    remaining_seconds: int = 0
    is_time_expired: bool = False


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
    feedback_mode: FeedbackMode = "simulation"
    enable_followups: bool = True
    status: SessionStatus
    current_question_position: int
    total_questions: int
    duration_minutes: int
    total_tokens: int
    started_at: Optional[datetime] = None
    ended_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    overall_score: Optional[float] = None


class CategoryPerformanceSummary(BaseModel):
    """Category-level aggregate evaluation metrics for the final report."""

    category: str
    evaluated_count: int
    average_score: float


class QuestionAnswerFeedbackItem(BaseModel):
    """Per-question answer and evaluation review item for the final report."""

    question_id: str
    order_index: int
    category: str
    subcategory: str
    difficulty: str
    question_text: str
    answer_id: Optional[str] = None
    answer_content: Optional[str] = None
    evaluation: Optional[AnswerEvaluationResponse] = None
    followups: list[FollowUpCandidateView] = Field(default_factory=list)


class InterviewReportResponse(BaseModel):
    """Comprehensive post-interview performance report grounded in real Phase 6 evaluations."""

    session: InterviewSessionResponse
    overall_score: Optional[float] = None
    has_sufficient_evaluations: bool = False
    evaluated_answers_count: int = 0
    failed_or_pending_evaluations_count: int = 0
    dimension_averages: Optional[dict[str, float]] = None
    category_performance: list[CategoryPerformanceSummary] = Field(default_factory=list)
    total_original_questions: int
    answered_original_questions: int
    unanswered_original_questions: int
    total_followup_questions: int
    answered_followup_questions: int
    strongest_areas: list[str] = Field(default_factory=list)
    weakest_areas: list[str] = Field(default_factory=list)
    common_mistakes: list[str] = Field(default_factory=list)
    missing_concepts: list[str] = Field(default_factory=list)
    improvement_recommendations: list[str] = Field(default_factory=list)
    next_preparation_steps: list[str] = Field(default_factory=list)
    disclaimer: str = (
        "This report reflects your performance on this mock session based on completed AI evaluations. "
        "It is a preparation guide, not a guarantee of hiring outcomes."
    )
    question_reviews: list[QuestionAnswerFeedbackItem] = Field(default_factory=list)


class InterviewComparisonItem(BaseModel):
    """Summary metrics for comparing completed interview sessions."""

    session_id: str
    target_role: str
    category: str
    difficulty: str
    status: SessionStatus
    overall_score: Optional[float] = None
    answered_questions: int
    total_questions: int
    total_followups: int
    duration_minutes: int
    created_at: datetime


class InterviewComparisonResponse(BaseModel):
    """Comparison across multiple historical interview sessions."""

    sessions: list[InterviewComparisonItem] = Field(default_factory=list)
    average_score_across_sessions: Optional[float] = None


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
    timer: Optional[InterviewTimerResponse] = None
    llm_tokens_used: Optional[int] = None
    llm_latency_ms: Optional[float] = None
