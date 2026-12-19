"""Pydantic schemas for Advanced Performance Analytics & Interview Readiness (Phase 14)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

ReadinessLabel = Literal[
    "Insufficient Evidence",
    "Needs Improvement",
    "Developing",
    "Interview Ready",
]
TrendDirection = Literal["improving", "stable", "worsening", "insufficient_data"]
RoadmapStatus = Literal["Not Started", "In Progress", "Completed"]


class TechnicalDimensionsSummary(BaseModel):
    technical_accuracy: Optional[float] = None
    conceptual_understanding: Optional[float] = None
    problem_solving_and_reasoning: Optional[float] = None
    completeness: Optional[float] = None
    communication_clarity: Optional[float] = None


class CodingPerformanceSummary(BaseModel):
    available: bool = False
    evaluated_coding_answers: int = 0
    average_overall_score: Optional[float] = None
    logic_correctness_summary: list[str] = Field(default_factory=list)
    edge_case_handling_summary: list[str] = Field(default_factory=list)
    time_complexity_notes: list[str] = Field(default_factory=list)
    space_complexity_notes: list[str] = Field(default_factory=list)
    optimization_opportunities: list[str] = Field(default_factory=list)


class VoiceDeliverySummary(BaseModel):
    available: bool = False
    voice_turns_count: int = 0
    average_speaking_pace_wpm: Optional[float] = None
    average_filler_words_per_min: Optional[float] = None
    total_long_pauses: Optional[int] = None
    note: str = (
        "Computed strictly from Phase 10 voice turns; text answers never receive voice-delivery scores."
    )


class CategoryAnalyticsItem(BaseModel):
    category: str
    subcategory_breakdown: dict[str, float] = Field(default_factory=dict)
    evaluated_answers: int
    average_score: float
    min_score: float
    max_score: float
    sufficient_evidence: bool = True


class DifficultyAnalyticsItem(BaseModel):
    difficulty: str
    evaluated_answers: int
    average_score: float


class SessionTrendPoint(BaseModel):
    session_id: str
    target_role: str
    category: str
    difficulty: str
    communication_mode: str
    status: str
    created_at: datetime
    evaluated_answers: int
    total_questions: int
    evaluation_coverage_pct: float
    overall_score: Optional[float] = None
    technical_accuracy: Optional[float] = None
    problem_solving: Optional[float] = None
    communication_clarity: Optional[float] = None


class FairSessionComparisonResponse(BaseModel):
    session_a: SessionTrendPoint
    session_b: SessionTrendPoint
    comparable: bool
    comparability_warnings: list[str] = Field(default_factory=list)
    score_delta: Optional[float] = None
    technical_accuracy_delta: Optional[float] = None
    problem_solving_delta: Optional[float] = None
    communication_clarity_delta: Optional[float] = None


class MistakePatternItem(BaseModel):
    pattern_key: str
    pattern_label: str
    pattern_kind: Literal["mistake", "missing_concept", "coding_gap", "behavioral_gap"]
    occurrences: int
    session_count: int
    trend: TrendDirection
    severity: Literal["high", "medium", "low"]
    related_categories: list[str] = Field(default_factory=list)
    supporting_question_ids: list[str] = Field(default_factory=list)
    supporting_evaluation_ids: list[str] = Field(default_factory=list)
    sample_evidence: list[str] = Field(default_factory=list)


class ReadinessIndicator(BaseModel):
    domain: str
    label: ReadinessLabel
    score: Optional[float] = None
    evaluated_answers: int = 0
    sessions_covered: int = 0
    sufficient_evidence: bool = False
    evidence_summary: str
    strong_skills: list[str] = Field(default_factory=list)
    weak_skills: list[str] = Field(default_factory=list)


class ReadinessAssessmentResponse(BaseModel):
    candidate_session_id: str
    target_role: Optional[str] = None
    methodology_version: str
    overall_label: ReadinessLabel
    overall_score: Optional[float] = None
    completed_interviews: int
    evaluated_answers: int
    indicators: list[ReadinessIndicator] = Field(default_factory=list)
    thresholds: dict[str, float] = Field(default_factory=dict)
    disclaimer: str = (
        "Readiness reflects observed mock interview evidence only and does not guarantee hiring outcomes."
    )
    assessed_at: datetime


class RoadmapItemResponse(BaseModel):
    id: str
    skill_or_topic: str
    target_role: Optional[str] = None
    why_needed: str
    supporting_evidence: list[str] = Field(default_factory=list)
    priority: Literal["high", "medium", "low"]
    priority_score: float
    suggested_activity: str
    suggested_question_type: str
    target_difficulty: str
    completion_status: RoadmapStatus
    created_at: datetime
    updated_at: datetime


class RoadmapStatusUpdateRequest(BaseModel):
    completion_status: RoadmapStatus
    candidate_session_id: Optional[str] = None


class AnalyticsOverviewResponse(BaseModel):
    candidate_session_id: str
    methodology_version: str
    completed_interviews: int
    total_sessions: int
    evaluated_answers: int
    excluded_failed_evaluations: int
    excluded_low_confidence_evaluations: int
    overall_average_score: Optional[float] = None
    overall_trend: TrendDirection
    improvement_delta: Optional[float] = None
    strongest_category: Optional[str] = None
    weakest_category: Optional[str] = None
    technical_dimensions: TechnicalDimensionsSummary
    coding_performance: CodingPerformanceSummary
    voice_delivery: VoiceDeliverySummary
    difficulty_breakdown: list[DifficultyAnalyticsItem] = Field(default_factory=list)
    readiness: ReadinessAssessmentResponse
