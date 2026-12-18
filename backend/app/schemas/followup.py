"""Pydantic schemas for Intelligent Contextual Follow-up Engine (Phase 8)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

FollowUpType = Literal[
    "Deep-dive",
    "Cross-question",
    "Clarification",
    "Why/How",
    "Scenario-based",
    "Challenge",
    "Correction probe",
    "Alternative approach",
]
FollowUpPriority = Literal["high", "medium", "low"]
FollowUpDifficulty = Literal["Easy", "Medium", "Hard"]


class LLMFollowUpDecisionOutput(BaseModel):
    """Structured LLM output for deciding and generating a contextual follow-up."""

    should_generate_followup: bool
    followup_question_text: Optional[str] = Field(
        default=None,
        description="Single concise follow-up question if should_generate_followup is true.",
    )
    followup_type: Optional[FollowUpType] = None
    target_concept: Optional[str] = None
    reason_for_asking: str = Field(
        description="Evidence-based reason why a follow-up is or is not appropriate."
    )
    expected_response_focus: Optional[str] = Field(
        default=None,
        description="Internal focus of what a strong candidate follow-up answer should address.",
    )
    priority: FollowUpPriority = "medium"
    context_evidence: str = Field(
        description="Specific quote or factual observation from the candidate's answer."
    )
    estimated_response_time_minutes: int = Field(default=3, ge=1, le=15)


class FollowUpDecisionResult(BaseModel):
    """Complete validated follow-up decision returned internally and via API."""

    should_generate_followup: bool
    followup_id: Optional[str] = None
    session_id: str
    related_original_question_id: str
    related_answer_id: Optional[str] = None
    followup_type: Optional[FollowUpType] = None
    followup_question_text: Optional[str] = None
    target_concept: Optional[str] = None
    difficulty: FollowUpDifficulty
    followup_depth: int = Field(default=0, ge=0)
    priority: FollowUpPriority = "medium"
    estimated_response_time_minutes: int = 3
    context_evidence: str = ""
    # Internal fields are omitted when include_internal=False
    reason_for_asking: Optional[str] = None
    expected_response_focus: Optional[str] = None
    generation_status: str = "skipped"
    model_name: Optional[str] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: Optional[datetime] = None


class FollowUpTriggerRequest(BaseModel):
    """Optional manual trigger payload to evaluate/generate a follow-up for a session."""

    question_id: Optional[str] = Field(
        default=None,
        description="Original question ID (defaults to active/latest answered question).",
    )
    answer_id: Optional[str] = Field(
        default=None,
        description="Submitted answer ID (defaults to latest answer for the question).",
    )
    issue_immediately: bool = Field(
        default=False,
        description="If true and follow-up is generated, persist it as issued for the session.",
    )


class FollowUpCandidateView(BaseModel):
    """Candidate-safe view of a follow-up question (never exposes internal reason/focus)."""

    id: str
    session_id: str
    parent_question_id: str
    followup_type: str
    question_text: str
    target_concept: str
    difficulty: str
    followup_depth: int
    estimated_time_minutes: int
    generation_status: str
    created_at: datetime
