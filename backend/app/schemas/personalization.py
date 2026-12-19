"""Pydantic schemas for AI Personalization & Continuous Learning (Phase 17)."""

from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

MemoryCategory = Literal[
    "strength",
    "weakness",
    "mistake",
    "project",
    "learning",
    "preference",
]

RetentionStatus = Literal[
    "Improving",
    "Consistent",
    "Needs Reassessment",
    "Not Enough Evidence",
]

TaskCompletionStatus = Literal["Pending", "In Progress", "Completed"]


class PersonalizationMemoryItem(BaseModel):
    """Single categorized memory entry for a candidate."""

    id: str
    memory_category: MemoryCategory
    topic_key: str
    title: str
    content: str
    occurrence_count: int = 1
    source_session_id: Optional[str] = None
    source_evaluation_id: Optional[str] = None
    last_seen_at: datetime


class PracticeRecommendationItem(BaseModel):
    """Evidence-backed next practice recommendation."""

    topic: str
    reason: str
    supporting_evidence: list[str] = Field(default_factory=list)
    priority: Literal["High", "Medium", "Low"]
    target_role_relevance: str
    recommended_activity: str
    suggested_difficulty: Literal["Easy", "Medium", "Hard"]
    estimated_practice_minutes: int
    completion_status: TaskCompletionStatus = "Pending"


class TopicRetentionItem(BaseModel):
    """Knowledge retention and reassessment state for a topic."""

    topic_key: str
    topic_name: str
    category: str
    retention_status: RetentionStatus
    previous_score: Optional[float] = None
    latest_score: Optional[float] = None
    attempt_count: int = 0
    last_practiced_at: datetime


class InterviewSuggestionSummary(BaseModel):
    """Suggested next interview configuration based on candidate profile."""

    recommended_interview_type: str
    recommended_difficulty: Literal["Easy", "Medium", "Hard", "Adaptive"]
    recommended_categories: list[str] = Field(default_factory=list)
    rationale: str


class PersonalizationProfileResponse(BaseModel):
    """Centralized candidate personalization profile combining Phases 2-15."""

    candidate_session_id: str
    has_sufficient_history: bool
    completed_interviews: int = 0
    evaluated_answers: int = 0
    # A. Candidate context
    resume_id: Optional[str] = None
    resume_filename: Optional[str] = None
    jd_analysis_id: Optional[str] = None
    target_role: Optional[str] = None
    relevant_technical_skills: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    experience_level: str = "Not specified"
    # B. Performance context
    strongest_topics: list[str] = Field(default_factory=list)
    weakest_topics: list[str] = Field(default_factory=list)
    repeated_mistakes: list[str] = Field(default_factory=list)
    frequently_missing_concepts: list[str] = Field(default_factory=list)
    historical_category_performance: dict[str, float] = Field(default_factory=dict)
    current_difficulty_by_category: dict[str, str] = Field(default_factory=dict)
    improving_topics: list[str] = Field(default_factory=list)
    # C. Learning context
    completed_tasks_count: int = 0
    pending_tasks_count: int = 0
    previously_recommended_topics: list[str] = Field(default_factory=list)
    topics_requiring_reassessment: list[str] = Field(default_factory=list)
    recently_mastered_concepts: list[str] = Field(default_factory=list)
    # Suggestions & Memories
    interview_suggestions: InterviewSuggestionSummary
    memories: list[PersonalizationMemoryItem] = Field(default_factory=list)
    updated_at: datetime


class PreparationPlanRequest(BaseModel):
    """Configuration payload to generate or update a daily preparation plan."""

    candidate_session_id: str = Field(min_length=1, max_length=128)
    target_role: str = Field(default="Software Developer", min_length=1, max_length=200)
    daily_minutes: int = Field(default=45, ge=15, le=240)
    preferred_duration_minutes: int = Field(default=20, ge=10, le=90)
    preparation_focus: str = Field(default="Balanced", max_length=120)
    target_interview_date: Optional[str] = Field(default=None, max_length=32)


class PreparationPlanTaskItem(BaseModel):
    """Single task in a daily preparation plan."""

    id: str
    priority_rank: int
    topic: str
    activity_type: str
    reason: str
    difficulty: str
    estimated_minutes: int
    completion_status: TaskCompletionStatus
    completed_at: Optional[datetime] = None


class PreparationPlanResponse(BaseModel):
    """Daily preparation plan response."""

    id: str
    candidate_session_id: str
    target_role: str
    daily_minutes: int
    preferred_duration_minutes: int
    preparation_focus: str
    target_interview_date: Optional[str] = None
    total_planned_minutes: int
    tasks: list[PreparationPlanTaskItem] = Field(default_factory=list)
    updated_at: datetime


class PlanTaskStatusUpdateRequest(BaseModel):
    """Update completion status of a preparation plan task."""

    candidate_session_id: str = Field(min_length=1, max_length=128)
    completion_status: TaskCompletionStatus


class TopicLearningHistoryResponse(BaseModel):
    """Topic-level learning progress and reassessment recommendations."""

    candidate_session_id: str
    topics: list[TopicRetentionItem] = Field(default_factory=list)
    reassessment_recommendations: list[TopicRetentionItem] = Field(default_factory=list)
