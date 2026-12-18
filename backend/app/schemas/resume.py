"""Pydantic schemas for structured resume extraction and API responses."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class PersonalInformation(BaseModel):
    """Explicitly stated personal and contact details."""

    full_name: Optional[str] = Field(default=None, description="Candidate full name if stated.")
    email: Optional[str] = Field(default=None, description="Email address if stated.")
    phone_number: Optional[str] = Field(default=None, description="Phone number if stated.")
    location: Optional[str] = Field(default=None, description="City/state/country if stated.")
    linkedin_url: Optional[str] = Field(default=None, description="LinkedIn profile URL if stated.")
    github_url: Optional[str] = Field(default=None, description="GitHub profile URL if stated.")
    portfolio_url: Optional[str] = Field(default=None, description="Portfolio or personal website URL if stated.")


class EducationItem(BaseModel):
    """A single education entry from the resume."""

    degree: Optional[str] = Field(default=None, description="Degree or program name.")
    institution: Optional[str] = Field(default=None, description="College, university, or school name.")
    graduation_year: Optional[str] = Field(default=None, description="Graduation year or expected year if stated.")
    cgpa_or_percentage: Optional[str] = Field(default=None, description="CGPA, GPA, or percentage if explicitly stated.")
    source_page: Optional[int] = Field(default=None, description="1-based page number where this entry appears.")
    source_snippet: Optional[str] = Field(default=None, description="Short verbatim snippet supporting this entry.")


class SkillsProfile(BaseModel):
    """Categorized skills grounded strictly in the resume text."""

    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    libraries: list[str] = Field(default_factory=list)
    databases: list[str] = Field(default_factory=list)
    ai_ml_genai_skills: list[str] = Field(default_factory=list)
    developer_tools: list[str] = Field(default_factory=list)
    other_technical_skills: list[str] = Field(default_factory=list)
    soft_skills: list[str] = Field(
        default_factory=list,
        description="Only soft skills explicitly written in the resume; never inferred.",
    )
    source_pages: list[int] = Field(
        default_factory=list,
        description="1-based page numbers where skills are listed.",
    )


class ProjectItem(BaseModel):
    """A single project entry extracted from the resume."""

    project_name: str = Field(description="Project title as stated in the resume.")
    description: Optional[str] = Field(default=None, description="Brief factual summary of the project.")
    technologies_used: list[str] = Field(default_factory=list, description="Technologies explicitly associated with this project.")
    key_features: list[str] = Field(default_factory=list, description="Key features explicitly described.")
    stated_contribution: Optional[str] = Field(default=None, description="Candidate's stated role or contribution if mentioned.")
    challenges_or_achievements: list[str] = Field(default_factory=list, description="Challenges solved or measurable achievements if stated.")
    source_page: Optional[int] = Field(default=None, description="1-based page number where this project appears.")
    source_snippet: Optional[str] = Field(default=None, description="Short verbatim snippet supporting this project.")


class ExperienceItem(BaseModel):
    """A single work or internship experience entry."""

    company_name: Optional[str] = Field(default=None, description="Company or organization name.")
    role: Optional[str] = Field(default=None, description="Job title or internship role.")
    duration: Optional[str] = Field(default=None, description="Employment or internship duration if stated.")
    employment_details: Optional[str] = Field(
        default=None,
        description="Internship or employment type/details (e.g., Internship, Full-time, Remote) if stated.",
    )
    responsibilities: list[str] = Field(default_factory=list, description="Explicitly stated responsibilities or accomplishments.")
    source_page: Optional[int] = Field(default=None, description="1-based page number where this experience appears.")
    source_snippet: Optional[str] = Field(default=None, description="Short verbatim snippet supporting this entry.")


class AdditionalInformation(BaseModel):
    """Additional resume sections."""

    certifications: list[str] = Field(default_factory=list)
    achievements: list[str] = Field(default_factory=list)
    extracurricular_activities: list[str] = Field(default_factory=list)


class CandidateProfile(BaseModel):
    """Complete structured candidate profile extracted from a resume."""

    personal_information: PersonalInformation = Field(default_factory=PersonalInformation)
    education: list[EducationItem] = Field(default_factory=list)
    skills: SkillsProfile = Field(default_factory=SkillsProfile)
    projects: list[ProjectItem] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    additional_information: AdditionalInformation = Field(default_factory=AdditionalInformation)
    extraction_notes: list[str] = Field(
        default_factory=list,
        description="Factual notes about missing or incomplete sections without inventing data.",
    )


class ResumeSummaryResponse(BaseModel):
    """Lightweight resume metadata for listing stored resumes."""

    id: str
    session_id: Optional[str] = None
    original_filename: str
    file_size_bytes: int
    page_count: int
    processing_status: str
    llm_model: Optional[str] = None
    created_at: datetime
    processed_at: Optional[datetime] = None


class ResumeAnalysisResponse(ResumeSummaryResponse):
    """Full response returned after resume upload/analysis or retrieval."""

    error_message: Optional[str] = None
    reused_cached_analysis: bool = False
    structured_profile: Optional[CandidateProfile] = None
