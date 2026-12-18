"""Pydantic schemas for Job Description Intelligence, Hybrid Matching, and Gap Analysis."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class JDAnalyzeRequest(BaseModel):
    """Request payload for submitting a job description against a saved resume."""

    resume_id: str = Field(description="UUID of the saved resume to compare against.")
    company_name: str = Field(description="Target company name.")
    job_title: str = Field(description="Target job title.")
    jd_text: str = Field(description="Complete pasted job description text.")
    session_id: Optional[str] = Field(default=None)
    force_reanalyze: bool = Field(default=False)


class JobInformation(BaseModel):
    """Structured job metadata extracted strictly from the JD."""

    company_name: Optional[str] = Field(default=None)
    job_title: Optional[str] = Field(default=None)
    job_category: Optional[str] = Field(
        default=None,
        description="Role category such as Backend, GenAI/ML, Full-Stack, Data, DevOps, etc.",
    )
    employment_type: Optional[str] = Field(
        default=None,
        description="Internship, Full-time, Part-time, Contract, or null if unstated.",
    )
    experience_requirements: Optional[str] = Field(
        default=None,
        description="Years or level of experience stated in the JD.",
    )


class JDRequiredSkills(BaseModel):
    """Required technical skills extracted from the JD."""

    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    libraries: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    ai_ml_genai_technologies: list[str] = Field(default_factory=list)
    developer_tools: list[str] = Field(default_factory=list)
    other_technical_requirements: list[str] = Field(default_factory=list)


class JDPreferredSkills(BaseModel):
    """Preferred / nice-to-have skills extracted from the JD."""

    optional_technical_skills: list[str] = Field(default_factory=list)
    preferred_tools: list[str] = Field(default_factory=list)
    additional_qualifications: list[str] = Field(default_factory=list)


class JDResponsibilities(BaseModel):
    """Responsibilities and deliverables stated in the JD."""

    main_responsibilities: list[str] = Field(default_factory=list)
    expected_technical_work: list[str] = Field(default_factory=list)
    expected_deliverables: list[str] = Field(default_factory=list)


class JDQualifications(BaseModel):
    """Education and eligibility criteria extracted from the JD."""

    education_requirements: list[str] = Field(default_factory=list)
    experience_requirements: list[str] = Field(default_factory=list)
    other_eligibility_criteria: list[str] = Field(default_factory=list)


class JDExtractionProfile(BaseModel):
    """Complete structured representation of a job description."""

    job_information: JobInformation = Field(default_factory=JobInformation)
    required_skills: JDRequiredSkills = Field(default_factory=JDRequiredSkills)
    preferred_skills: JDPreferredSkills = Field(default_factory=JDPreferredSkills)
    responsibilities: JDResponsibilities = Field(default_factory=JDResponsibilities)
    qualifications: JDQualifications = Field(default_factory=JDQualifications)
    extraction_notes: list[str] = Field(
        default_factory=list,
        description="Factual notes about ambiguous or omitted sections in the JD.",
    )


class SkillMatchItem(BaseModel):
    """Hybrid match result for a single JD skill requirement."""

    skill: str
    category: str
    requirement_type: Literal["required", "preferred"]
    match_type: Literal["exact", "semantic", "weak_semantic", "missing"]
    similarity_score: float = Field(ge=0.0, le=1.0)
    matched_resume_item: Optional[str] = None
    evidence_status: Literal[
        "demonstrated",
        "mentioned_not_demonstrated",
        "learning_or_interest",
        "missing",
    ]
    evidence_detail: str


class ProjectRelevanceItem(BaseModel):
    """Relevance assessment for a candidate resume project against the JD."""

    project_name: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    relevance_level: Literal["high", "medium", "low"]
    matched_requirements: list[str] = Field(default_factory=list)
    reasoning: str


class ExperienceAlignment(BaseModel):
    """Comparison between JD experience requirements and resume experience."""

    jd_experience_requirement: Optional[str] = None
    candidate_experience_summary: str
    alignment_status: Literal["aligned", "partial", "gap", "not_specified"]
    alignment_score: float = Field(ge=0.0, le=1.0)
    reasoning: str


class EducationAlignment(BaseModel):
    """Comparison between JD education/qualifications and resume education."""

    jd_education_requirement: Optional[str] = None
    candidate_education_summary: str
    alignment_status: Literal["aligned", "partial", "gap", "not_specified"]
    alignment_score: float = Field(ge=0.0, le=1.0)
    reasoning: str


class ScoringBreakdown(BaseModel):
    """Transparent weighted job-fit scoring breakdown (0-100)."""

    required_skills_score: float = Field(ge=0.0, le=100.0)
    preferred_skills_score: float = Field(ge=0.0, le=100.0)
    project_relevance_score: float = Field(ge=0.0, le=100.0)
    experience_alignment_score: float = Field(ge=0.0, le=100.0)
    education_qualifications_score: float = Field(ge=0.0, le=100.0)
    weights: dict[str, float]
    total_score: float = Field(ge=0.0, le=100.0)
    methodology_note: str


class PreparationReport(BaseModel):
    """Personalized preparation gap analysis grounded in JD and resume evidence."""

    strong_matching_areas: list[str] = Field(default_factory=list)
    missing_or_weak_skills: list[str] = Field(default_factory=list)
    relevant_projects: list[str] = Field(default_factory=list)
    experience_gaps: list[str] = Field(default_factory=list)
    key_jd_requirements_to_understand: list[str] = Field(default_factory=list)
    recommended_priorities: list[str] = Field(default_factory=list)
    study_roadmap: list[str] = Field(default_factory=list)


class LLMSkillEvidenceAssessment(BaseModel):
    """LLM contextual judgment for a single JD skill against the candidate's resume."""

    skill: str
    evidence_status: Literal[
        "demonstrated",
        "mentioned_not_demonstrated",
        "learning_or_interest",
        "missing",
    ]
    evidence_detail: str


class LLMMatchingReasoningOutput(BaseModel):
    """Structured LLM reasoning output combining skill context, projects, experience, and prep."""

    skill_assessments: list[LLMSkillEvidenceAssessment] = Field(default_factory=list)
    project_relevance: list[ProjectRelevanceItem] = Field(default_factory=list)
    experience_alignment: ExperienceAlignment
    education_alignment: EducationAlignment
    preparation_report: PreparationReport


class JDAnalysisSummaryResponse(BaseModel):
    """Lightweight summary for listing saved JD analyses."""

    id: str
    resume_id: str
    session_id: Optional[str] = None
    company_name: str
    job_title: str
    match_score: Optional[float] = None
    processing_status: str
    llm_model: Optional[str] = None
    embedding_model: Optional[str] = None
    created_at: datetime
    processed_at: Optional[datetime] = None


class JDAnalysisResponse(JDAnalysisSummaryResponse):
    """Full JD Intelligence & Resume Matching response."""

    error_message: Optional[str] = None
    reused_cached_analysis: bool = False
    extracted_jd_profile: Optional[JDExtractionProfile] = None
    scoring_breakdown: Optional[ScoringBreakdown] = None
    matched_requirements: list[SkillMatchItem] = Field(default_factory=list)
    missing_or_weak_requirements: list[SkillMatchItem] = Field(default_factory=list)
    project_relevance: list[ProjectRelevanceItem] = Field(default_factory=list)
    experience_alignment: Optional[ExperienceAlignment] = None
    education_alignment: Optional[EducationAlignment] = None
    preparation_report: Optional[PreparationReport] = None
