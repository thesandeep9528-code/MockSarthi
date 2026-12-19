"""Pydantic schemas for Real-World Interview Simulation & Benchmarking (Phase 15)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

TargetLevel = Literal["Internship", "Entry-level/Fresher", "Junior-level"]
SimulationType = Literal[
    "Technical Interview",
    "Coding and Problem-Solving Interview",
    "Project Deep-Dive Interview",
    "HR and Behavioral Interview",
    "Mixed Technical + HR Interview",
]
BenchmarkBand = Literal[
    "Insufficient Evidence",
    "Below Expected",
    "Approaching Expected",
    "Meets Expected",
    "Above Expected",
]


class RoleBenchmarkProfile(BaseModel):
    """Configurable internal practice benchmark profile for an entry-level role."""

    profile_name: str
    relevant_dimensions: list[str]
    dimension_weights: dict[str, float]
    expected_skills: list[str]
    expected_score_by_level: dict[str, float]
    minimum_evaluated_answers: int = 2


class SimulationStructurePlan(BaseModel):
    """Selected interview sections based on simulation type and duration."""

    simulation_type: SimulationType
    target_level: TargetLevel
    duration_minutes: int
    sections: list[str]
    mapped_question_category: str


class DimensionBenchmarkComparison(BaseModel):
    dimension: str
    candidate_score: Optional[float] = None
    expected_benchmark: float
    difference: Optional[float] = None
    status: BenchmarkBand


class BenchmarkReportResponse(BaseModel):
    """Comprehensive post-simulation benchmark report grounded in Phase 6 & 14 records."""

    session_id: str
    benchmark_profile: str
    target_level: str
    simulation_type: str
    benchmark_version: str
    jd_used: bool = False

    # A. Overall Performance
    overall_score: Optional[float] = None
    benchmark_band: BenchmarkBand
    evaluated_answers: int
    total_questions: int
    evaluation_coverage_pct: float
    duration_minutes: int

    # B. Dimension-wise Comparison
    dimension_comparisons: list[DimensionBenchmarkComparison] = Field(default_factory=list)

    # C. Role Readiness
    strongest_relevant_skills: list[str] = Field(default_factory=list)
    weakest_relevant_skills: list[str] = Field(default_factory=list)
    skills_meeting_expectations: list[str] = Field(default_factory=list)
    skills_requiring_improvement: list[str] = Field(default_factory=list)

    # D. Interview Feedback
    strong_answers: list[str] = Field(default_factory=list)
    weak_answers: list[str] = Field(default_factory=list)
    repeated_mistakes: list[str] = Field(default_factory=list)
    missing_concepts: list[str] = Field(default_factory=list)
    improvement_priorities: list[str] = Field(default_factory=list)

    # E. Recommended Next Practice
    recommended_categories: list[str] = Field(default_factory=list)
    recommended_difficulty: str = "Medium"
    recommended_topics: list[str] = Field(default_factory=list)
    recommended_next_simulation: str = "Mixed Technical + HR Interview"

    disclaimer: str = (
        "Internal MockSarthi practice benchmark based on configurable internship/fresher expectations. "
        "Does not represent verified employer hiring standards or real hiring probabilities."
    )
    created_at: datetime


class HistoricalBenchmarkComparisonResponse(BaseModel):
    """Fair historical comparison between two simulated interview sessions."""

    previous_session_id: str
    latest_session_id: str
    comparable: bool
    comparability_warnings: list[str] = Field(default_factory=list)
    previous_score: Optional[float] = None
    latest_score: Optional[float] = None
    score_difference: Optional[float] = None
    previous_band: BenchmarkBand
    latest_band: BenchmarkBand
    category_improvements: dict[str, float] = Field(default_factory=dict)
    persistent_weaknesses: list[str] = Field(default_factory=list)
    newly_improved_skills: list[str] = Field(default_factory=list)
