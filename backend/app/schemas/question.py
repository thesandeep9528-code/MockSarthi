"""Pydantic schemas for Intelligent Interview Question Generation (Phase 4)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

InterviewCategory = Literal[
    "Technical",
    "Project-Based",
    "Coding",
    "Problem-Solving",
    "HR",
    "Behavioral",
    "Scenario-Based",
    "Mixed",
]

DifficultyLevel = Literal["Easy", "Medium", "Hard", "Adaptive"]
ResolvedDifficulty = Literal["Easy", "Medium", "Hard"]
SourceContextType = Literal["resume", "jd", "general_knowledge"]
CognitiveLevel = Literal[
    "Remembering",
    "Understanding",
    "Applying",
    "Analyzing",
    "Evaluating",
    "Decision-Making",
]


class QuestionGenerationRequest(BaseModel):
    """Configuration payload for generating a personalized interview question set."""

    resume_id: str = Field(description="UUID of the analyzed resume.")
    jd_analysis_id: Optional[str] = Field(
        default=None,
        description="Optional UUID of a saved JD analysis.",
    )
    target_role: str = Field(description="Target internship or fresher job role.")
    category: InterviewCategory
    difficulty: DifficultyLevel = Field(default="Medium")
    question_count: int = Field(default=5, ge=1, le=20)
    duration_minutes: int = Field(default=30, ge=5, le=180)
    session_id: Optional[str] = Field(default=None)
    candidate_session_id: Optional[str] = Field(default=None)


class CodingExampleCase(BaseModel):
    """A single input/output example for a coding problem."""

    input: str
    output: str
    explanation: Optional[str] = None


class CodingProblemSpec(BaseModel):
    """Complete coding problem specification (required for Coding questions)."""

    problem_statement: str
    input_output_spec: str
    constraints: list[str] = Field(default_factory=list)
    example_test_cases: list[CodingExampleCase] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    expected_concepts: list[str] = Field(default_factory=list)


class AdaptiveMetadata(BaseModel):
    """Compatible metadata for Phase 5+ adaptive interview difficulty."""

    adaptive_ready: bool = True
    difficulty_tier_numeric: int = Field(ge=1, le=3, description="1=Easy, 2=Medium, 3=Hard")
    step_up_hint: Optional[str] = None
    step_down_hint: Optional[str] = None


class InterviewerGuidance(BaseModel):
    """Internal interviewer evaluation criteria and follow-up guidance (hidden from candidate view)."""

    interview_objective: str
    evaluation_criteria: list[str] = Field(default_factory=list)
    follow_up_suggestions: list[str] = Field(default_factory=list)
    cognitive_level: CognitiveLevel
    adaptive_metadata: AdaptiveMetadata = Field(default_factory=AdaptiveMetadata)


class LLMGeneratedQuestion(BaseModel):
    """Structured question output produced by the OpenAI model."""

    question_text: str
    category: InterviewCategory
    subcategory: str
    difficulty: ResolvedDifficulty
    question_type: str = Field(
        description="e.g., Conceptual, Practical, Architecture, Debugging, Coding, STAR-Behavioral, Workplace-Scenario"
    )
    related_skill: Optional[str] = None
    related_concept: Optional[str] = None
    source_context: SourceContextType
    source_evidence: Optional[str] = Field(
        default=None,
        description="Verbatim or factual reference to the resume project/skill or JD requirement.",
    )
    estimated_time_minutes: int = Field(ge=1, le=60)
    coding_spec: Optional[CodingProblemSpec] = None
    interviewer_guidance: InterviewerGuidance


class LLMNonCodingQuestion(BaseModel):
    """Structured question output for non-Coding categories (no coding_spec in schema)."""

    question_text: str
    category: InterviewCategory
    subcategory: str
    difficulty: ResolvedDifficulty
    question_type: str = Field(
        description="e.g., Conceptual, Practical, Architecture, Debugging, STAR-Behavioral, Workplace-Scenario"
    )
    related_skill: Optional[str] = None
    related_concept: Optional[str] = None
    source_context: SourceContextType
    source_evidence: Optional[str] = Field(
        default=None,
        description="Brief factual reference to the resume project/skill or JD requirement.",
    )
    estimated_time_minutes: int = Field(ge=1, le=60)
    interviewer_guidance: InterviewerGuidance


class LLMNonCodingQuestionSetOutput(BaseModel):
    """Structured response wrapper for non-Coding question generation."""

    distribution_rationale: str
    questions: list[LLMNonCodingQuestion] = Field(default_factory=list)


class LLMQuestionSetOutput(BaseModel):
    """Structured response wrapper returned by OpenAI for question generation."""

    distribution_rationale: str
    questions: list[LLMGeneratedQuestion] = Field(default_factory=list)


class CandidateQuestionView(BaseModel):
    """Candidate-facing question representation (never exposes internal evaluation guidance)."""

    id: str
    order_index: int
    question_text: str
    category: str
    subcategory: str
    difficulty: str
    question_type: str
    related_skill: Optional[str] = None
    related_concept: Optional[str] = None
    source_context: str
    source_evidence: Optional[str] = None
    estimated_time_minutes: int
    coding_spec: Optional[CodingProblemSpec] = None


class QuestionDetailView(CandidateQuestionView):
    """Full question view including internal interviewer guidance (when explicitly requested)."""

    interviewer_guidance: Optional[InterviewerGuidance] = None


class QuestionSetSummaryResponse(BaseModel):
    """Lightweight summary for listing saved question sets."""

    id: str
    resume_id: str
    jd_analysis_id: Optional[str] = None
    session_id: Optional[str] = None
    target_role: str
    category: str
    difficulty: str
    requested_question_count: int
    generated_question_count: int
    duration_minutes: int
    generation_status: str
    llm_model: Optional[str] = None
    total_tokens: Optional[int] = None
    latency_ms: Optional[float] = None
    created_at: datetime
    completed_at: Optional[datetime] = None


class QuestionSetResponse(QuestionSetSummaryResponse):
    """Full question set response returned by the API."""

    error_message: Optional[str] = None
    distribution_rationale: Optional[str] = None
    questions: list[QuestionDetailView] = Field(default_factory=list)
