"""Pydantic schemas for the Adaptive Difficulty Engine (Phase 7)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

DifficultyTier = Literal["Easy", "Medium", "Hard"]
PerformanceTrend = Literal[
    "improving",
    "declining",
    "stable",
    "mixed",
    "insufficient_data",
]


class AdaptiveDecisionResponse(BaseModel):
    """Structured output for a single adaptive difficulty decision."""

    id: Optional[str] = None
    session_id: str
    category: str
    previous_difficulty: DifficultyTier
    new_difficulty: DifficultyTier
    difficulty_changed: bool
    evaluations_considered: int = Field(ge=0)
    recent_average_score: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    performance_trend: PerformanceTrend
    decision_reason: str
    selected_question_id: Optional[str] = None
    source_strategy: str = "none"
    created_at: Optional[datetime] = None


class CategoryDifficultyStateResponse(BaseModel):
    """Current adaptive difficulty state for one category within a session."""

    category: str
    current_difficulty: DifficultyTier
    last_average_score: Optional[float] = None
    evaluations_considered: int = 0
    performance_trend: PerformanceTrend = "insufficient_data"
    updated_at: Optional[datetime] = None


class AdaptiveStatusResponse(BaseModel):
    """Overall adaptive difficulty status for an interview session."""

    session_id: str
    session_difficulty_mode: str
    adaptive_enabled: bool
    current_difficulty: DifficultyTier
    category_states: list[CategoryDifficultyStateResponse] = Field(default_factory=list)


class PerformanceTrendResponse(BaseModel):
    """Recent evaluation performance trend used by adaptive decisions."""

    session_id: str
    category: str
    evaluations_considered: int
    recent_scores: list[float] = Field(default_factory=list)
    average_score: Optional[float] = None
    performance_trend: PerformanceTrend
