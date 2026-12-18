"""Pydantic schemas for Intelligent Answer Evaluation (Phase 6)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator

EvaluationStatus = Literal["pending", "completed", "failed"]
EvaluationConfidence = Literal["high", "medium", "low"]


class DimensionScores(BaseModel):
    """Normalized 0-100 evaluation dimension scores."""

    technical_accuracy: float = Field(ge=0.0, le=100.0)
    conceptual_understanding: float = Field(ge=0.0, le=100.0)
    problem_solving_and_reasoning: float = Field(ge=0.0, le=100.0)
    completeness: float = Field(ge=0.0, le=100.0)
    communication_clarity: float = Field(ge=0.0, le=100.0)


class CategoryWeights(BaseModel):
    """Percentage weights (summing to 100) for a question category."""

    technical_accuracy: float = Field(ge=0.0, le=100.0)
    conceptual_understanding: float = Field(ge=0.0, le=100.0)
    problem_solving_and_reasoning: float = Field(ge=0.0, le=100.0)
    completeness: float = Field(ge=0.0, le=100.0)
    communication_clarity: float = Field(ge=0.0, le=100.0)

    @model_validator(mode="after")
    def check_weights_sum_to_100(self) -> "CategoryWeights":
        total = (
            self.technical_accuracy
            + self.conceptual_understanding
            + self.problem_solving_and_reasoning
            + self.completeness
            + self.communication_clarity
        )
        if abs(total - 100.0) > 1e-6:
            raise ValueError(f"Evaluation weights must sum to 100.0, got {total}.")
        return self


class CodingEvaluationDetails(BaseModel):
    """Coding-specific evaluation breakdown (only populated for Coding questions)."""

    logic_correctness: str = Field(description="Assessment of algorithmic correctness and approach.")
    edge_case_handling: str = Field(description="Assessment of edge cases and boundary conditions.")
    time_complexity: Optional[str] = Field(default=None, description="Estimated Big-O time complexity.")
    space_complexity: Optional[str] = Field(default=None, description="Estimated Big-O space complexity.")
    optimization_opportunities: list[str] = Field(default_factory=list)
    corrected_or_improved_solution: Optional[str] = Field(
        default=None,
        description="Corrected or cleaner solution when appropriate.",
    )


class BehavioralSTARDetails(BaseModel):
    """STAR evaluation breakdown (only populated for Behavioral questions)."""

    situation: Optional[str] = Field(default=None, description="Identified Situation element, if present.")
    task: Optional[str] = Field(default=None, description="Identified Task element, if present.")
    action: Optional[str] = Field(default=None, description="Identified Action element, if present.")
    result: Optional[str] = Field(default=None, description="Identified Result element, if present.")
    missing_star_elements: list[str] = Field(default_factory=list)


class BaseLLMEvaluationOutput(BaseModel):
    """Structured LLM output for standard (non-Coding, non-Behavioral) questions."""

    dimension_scores: DimensionScores
    evaluation_confidence: EvaluationConfidence
    summary: str = Field(description="Concise 1-2 sentence evaluation summary.")
    strengths: list[str] = Field(default_factory=list)
    incorrect_statements: list[str] = Field(default_factory=list)
    missing_concepts: list[str] = Field(default_factory=list)
    explanations_of_gaps: list[str] = Field(
        default_factory=list,
        description="Specific explanations of why items were incorrect or missing.",
    )
    improvement_suggestions: list[str] = Field(default_factory=list)
    expected_answer_points: list[str] = Field(default_factory=list)
    ideal_answer: str = Field(description="Clear, concise ideal answer or expected solution.")
    evidence_and_reasoning: str = Field(
        description="Concrete evidence from the candidate's answer justifying the scores."
    )
    limitations: list[str] = Field(
        default_factory=list,
        description="Explicit notes if the answer was ambiguous, brief, or lacked context.",
    )


class CodingLLMEvaluationOutput(BaseLLMEvaluationOutput):
    """Structured LLM output for Coding questions."""

    coding_details: CodingEvaluationDetails


class BehavioralLLMEvaluationOutput(BaseLLMEvaluationOutput):
    """Structured LLM output for Behavioral questions."""

    behavioral_star: BehavioralSTARDetails


class EvaluationFeedback(BaseModel):
    """Stored & API-returned public feedback payload (never exposes hidden criteria or prompts)."""

    summary: str
    strengths: list[str] = Field(default_factory=list)
    incorrect_statements: list[str] = Field(default_factory=list)
    missing_concepts: list[str] = Field(default_factory=list)
    explanations_of_gaps: list[str] = Field(default_factory=list)
    improvement_suggestions: list[str] = Field(default_factory=list)
    expected_answer_points: list[str] = Field(default_factory=list)
    ideal_answer: str
    evidence_and_reasoning: str
    limitations: list[str] = Field(default_factory=list)
    coding_details: Optional[CodingEvaluationDetails] = None
    behavioral_star: Optional[BehavioralSTARDetails] = None


class AnswerEvaluationResponse(BaseModel):
    """API response representing the evaluation of one submitted interview answer."""

    id: str
    answer_id: str
    question_id: str
    session_id: str
    overall_score: Optional[float] = None
    dimension_scores: Optional[DimensionScores] = None
    weights_used: Optional[dict[str, float]] = None
    feedback: Optional[EvaluationFeedback] = None
    evaluation_confidence: Optional[EvaluationConfidence] = None
    model_name: Optional[str] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    evaluation_status: EvaluationStatus
    error_message: Optional[str] = None
    attempt_count: int = 0
    created_at: datetime
    updated_at: datetime
