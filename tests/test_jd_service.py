"""Tests for Phase 3: Job Description Intelligence, Embeddings, Scoring, and API."""

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.exceptions import JDValidationError
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.job_description import (
    EducationAlignment,
    ExperienceAlignment,
    JDAnalyzeRequest,
    LLMMatchingReasoningOutput,
    LLMSkillEvidenceAssessment,
    PreparationReport,
    ProjectRelevanceItem,
)
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ExperienceItem,
    PersonalInformation,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.embedding_service import cosine_similarity, find_best_semantic_match
from backend.app.services.jd_service import build_skill_matches_and_score, validate_jd_input


def test_cosine_similarity_and_semantic_thresholds() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([1.0, 0.0], [0.0, 1.0]) == pytest.approx(0.0)

    strong = find_best_semantic_match(
        query_embedding=[1.0, 0.1],
        candidate_items=["PostgreSQL", "Docker"],
        candidate_embeddings=[[0.99, 0.1], [0.0, 1.0]],
        strong_threshold=0.72,
        weak_threshold=0.55,
    )
    assert strong.match_type == "semantic"
    assert strong.matched_item == "PostgreSQL"

    weak = find_best_semantic_match(
        query_embedding=[0.6, 0.8],
        candidate_items=["Some Skill"],
        candidate_embeddings=[[1.0, 0.0]],
        strong_threshold=0.72,
        weak_threshold=0.55,
    )
    assert weak.match_type == "weak_semantic"


def test_jd_input_validation_rejects_empty_short_and_too_long() -> None:
    settings = get_settings()

    with pytest.raises(JDValidationError, match="Company name"):
        validate_jd_input(
            JDAnalyzeRequest(resume_id="r1", company_name="  ", job_title="Intern", jd_text="A" * 100),
            settings,
        )

    with pytest.raises(JDValidationError, match="too short"):
        validate_jd_input(
            JDAnalyzeRequest(resume_id="r1", company_name="Acme", job_title="Intern", jd_text="Too short"),
            settings,
        )

    with pytest.raises(JDValidationError, match="maximum length"):
        validate_jd_input(
            JDAnalyzeRequest(
                resume_id="r1",
                company_name="Acme",
                job_title="Intern",
                jd_text="X" * (settings.max_jd_text_chars + 1),
            ),
            settings,
        )


def test_scoring_consistency_and_false_positive_prevention() -> None:
    settings = get_settings()
    signals = [
        {
            "skill": "Python",
            "category": "programming_languages",
            "requirement_type": "required",
            "match_type": "exact",
            "similarity_score": 1.0,
            "matched_resume_item": "Python",
        },
        {
            "skill": "Kubernetes",
            "category": "developer_tools",
            "requirement_type": "required",
            "match_type": "exact",
            "similarity_score": 1.0,
            "matched_resume_item": "Kubernetes",
        },
        {
            "skill": "Kafka",
            "category": "other_technical_requirements",
            "requirement_type": "required",
            "match_type": "weak_semantic",
            "similarity_score": 0.60,
            "matched_resume_item": "Redis",
        },
    ]
    reasoning = LLMMatchingReasoningOutput(
        skill_assessments=[
            LLMSkillEvidenceAssessment(
                skill="Python",
                evidence_status="demonstrated",
                evidence_detail="Used in FastAPI project.",
            ),
            LLMSkillEvidenceAssessment(
                skill="Kubernetes",
                evidence_status="mentioned_not_demonstrated",
                evidence_detail="Listed in skills section without project/work usage.",
            ),
            LLMSkillEvidenceAssessment(
                skill="Kafka",
                evidence_status="missing",
                evidence_detail="Redis is not equivalent to Kafka.",
            ),
        ],
        project_relevance=[
            ProjectRelevanceItem(
                project_name="TaskFlow API",
                relevance_score=0.80,
                relevance_level="high",
                matched_requirements=["Python"],
                reasoning="Built REST APIs in Python.",
            )
        ],
        experience_alignment=ExperienceAlignment(
            jd_experience_requirement=None,
            candidate_experience_summary="1 internship",
            alignment_status="not_specified",
            alignment_score=0.5,
            reasoning="JD did not specify experience.",
        ),
        education_alignment=EducationAlignment(
            jd_education_requirement=None,
            candidate_education_summary="B.Tech CSE",
            alignment_status="not_specified",
            alignment_score=0.5,
            reasoning="JD did not specify education.",
        ),
        preparation_report=PreparationReport(
            strong_matching_areas=["Python demonstrated in TaskFlow API"],
            missing_or_weak_skills=["Kafka (missing)", "Kubernetes (not demonstrated)"],
        ),
    )

    matched, missing_or_weak, breakdown = build_skill_matches_and_score(signals, reasoning, settings)

    # Required skills credits: Python=1.0, Kubernetes(mentioned_not_demonstrated)=0.5, Kafka(missing)=0.0 -> 50.0
    assert breakdown.required_skills_score == 50.0
    # Preferred skills omitted -> neutral 50.0 (not treated as failure)
    assert breakdown.preferred_skills_score == 50.0
    assert breakdown.experience_alignment_score == 50.0
    assert breakdown.education_qualifications_score == 50.0
    assert breakdown.project_relevance_score == 80.0
    assert 0.0 <= breakdown.total_score <= 100.0
    assert any(m.skill == "Kafka" for m in missing_or_weak)
    assert any(m.skill == "Python" for m in matched)


def _create_sample_resume_in_db() -> str:
    """Insert a realistic completed ResumeRecord into PostgreSQL for JD integration tests."""
    init_db()
    resume_id = str(uuid.uuid4())
    profile = CandidateProfile(
        personal_information=PersonalInformation(full_name="Rohan Mehta", email="rohan@example.com"),
        education=[
            EducationItem(
                degree="B.Tech in Computer Science",
                institution="NIT Surathkal",
                graduation_year="2025",
                cgpa_or_percentage="8.6 CGPA",
                source_page=1,
            )
        ],
        skills=SkillsProfile(
            programming_languages=["Python", "SQL"],
            frameworks=["FastAPI", "Streamlit"],
            libraries=["PyMuPDF", "Pydantic", "SQLAlchemy"],
            databases=["PostgreSQL"],
            ai_ml_genai_skills=["OpenAI API", "Prompt Engineering"],
            developer_tools=["Git", "Docker"],
            soft_skills=[],
        ),
        projects=[
            ProjectItem(
                project_name="DocuQuery AI",
                description="Built a Python FastAPI service using OpenAI API and PostgreSQL to parse and query technical PDFs.",
                technologies_used=["Python", "FastAPI", "OpenAI API", "PostgreSQL", "SQLAlchemy"],
                key_features=["PDF extraction", "Structured JSON output"],
                stated_contribution="Designed backend APIs and database schema",
                source_page=1,
            )
        ],
        experience=[
            ExperienceItem(
                company_name="CloudPulse Tech",
                role="Backend Developer Intern",
                duration="May 2024 - Jul 2024",
                employment_details="Internship",
                responsibilities=["Developed REST endpoints in FastAPI", "Wrote PostgreSQL queries and unit tests"],
                source_page=1,
            )
        ],
    )
    session = get_session_factory()()
    try:
        rec = ResumeRecord(
            id=resume_id,
            session_id="phase3-test-session",
            original_filename="rohan_test.pdf",
            file_path="storage/resumes/rohan_test.pdf",
            file_size_bytes=1024,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            page_count=1,
            extracted_text="[Page 1]\nRohan Mehta - Python, FastAPI, PostgreSQL, OpenAI API.",
            structured_profile=profile.model_dump(),
            processing_status="completed",
            llm_model="gpt-4o-mini",
        )
        session.add(rec)
        session.commit()
    finally:
        session.close()
    return resume_id


def _cleanup_test_records(resume_id: str) -> None:
    session = get_session_factory()()
    try:
        jds = session.query(JobDescriptionAnalysisRecord).filter(
            JobDescriptionAnalysisRecord.resume_id == resume_id
        ).all()
        for jd in jds:
            session.delete(jd)
        res = session.get(ResumeRecord, resume_id)
        if res:
            session.delete(res)
        session.commit()
    finally:
        session.close()


def test_live_jd_analysis_scenarios_and_persistence(client: TestClient) -> None:
    """Integration test against live OpenAI + PostgreSQL across diverse JD types."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live integration test.")

    resume_id = _create_sample_resume_in_db()
    try:
        # 1. GenAI Internship JD (high match)
        genai_resp = client.post(
            "/api/v1/jds/analyze",
            json={
                "resume_id": resume_id,
                "company_name": "NovaAI",
                "job_title": "GenAI Engineering Intern",
                "jd_text": (
                    "NovaAI is hiring a GenAI Engineering Intern. "
                    "Required Skills: Python, FastAPI, OpenAI API, Prompt Engineering, PostgreSQL. "
                    "Preferred Skills: Docker, Vector Databases (pgvector). "
                    "Responsibilities: Build LLM-powered backend services and structured output pipelines. "
                    "Qualifications: Pursuing B.Tech/B.E. in Computer Science."
                ),
                "session_id": "phase3-test-session",
            },
        )
        assert genai_resp.status_code == 201, genai_resp.text
        genai_data = genai_resp.json()
        assert genai_data["processing_status"] == "completed"
        assert genai_data["match_score"] >= 50.0

        # 2. Non-matching Embedded Firmware JD (low match)
        mismatch_resp = client.post(
            "/api/v1/jds/analyze",
            json={
                "resume_id": resume_id,
                "company_name": "SiliconCore",
                "job_title": "Embedded Firmware Intern",
                "jd_text": (
                    "Looking for an Embedded Firmware Intern. "
                    "Required Skills: Embedded C, C++, RTOS, ARM Cortex-M, SPI, I2C, UART, Oscilloscope debugging. "
                    "Preferred Skills: Verilog, FPGA synthesis. "
                    "Responsibilities: Write bare-metal device drivers and board bring-up firmware."
                ),
                "session_id": "phase3-test-session",
            },
        )
        assert mismatch_resp.status_code == 201, mismatch_resp.text
        mismatch_data = mismatch_resp.json()
        assert mismatch_data["match_score"] < genai_data["match_score"]
        assert len(mismatch_data["missing_or_weak_requirements"]) > 0

        # 3. Incomplete & ambiguous JD
        incomplete_resp = client.post(
            "/api/v1/jds/analyze",
            json={
                "resume_id": resume_id,
                "company_name": "StealthStartup",
                "job_title": "SQL & Data Intern",
                "jd_text": (
                    "Join our data team as a SQL & Data Intern. "
                    "You will write SQL queries against PostgreSQL, work with modern data tooling, "
                    "and collaborate on analytics pipelines."
                ),
                "session_id": "phase3-test-session",
            },
        )
        assert incomplete_resp.status_code == 201, incomplete_resp.text

        # 4. Very long JD
        long_jd = (
            "Backend Python Intern at ScaleCorp. Required Skills: Python, FastAPI, PostgreSQL, SQLAlchemy, Git. "
            "Preferred Skills: Redis, Kubernetes. "
            + ("Responsibilities include designing scalable REST APIs and writing automated tests. " * 40)
        )
        long_resp = client.post(
            "/api/v1/jds/analyze",
            json={
                "resume_id": resume_id,
                "company_name": "ScaleCorp",
                "job_title": "Python Backend Intern",
                "jd_text": long_jd,
                "session_id": "phase3-test-session",
            },
        )
        assert long_resp.status_code == 201, long_resp.text

        # 5. Verify listing and retrieval endpoints
        list_resp = client.get("/api/v1/jds", params={"resume_id": resume_id})
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 4

        detail_resp = client.get(f"/api/v1/jds/{genai_data['id']}")
        assert detail_resp.status_code == 200
        assert detail_resp.json()["company_name"] == "NovaAI"
    finally:
        _cleanup_test_records(resume_id)
