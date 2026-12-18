"""Tests for Phase 4: Intelligent Interview Question Generation Engine."""

import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.exceptions import QuestionValidationError
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.question import QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.job_description import JDExtractionProfile, JDRequiredSkills, JDPreferredSkills
from backend.app.schemas.question import (
    AdaptiveMetadata,
    CodingExampleCase,
    CodingProblemSpec,
    InterviewerGuidance,
    LLMGeneratedQuestion,
    QuestionGenerationRequest,
)
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ExperienceItem,
    PersonalInformation,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.question_service import (
    build_generation_context,
    validate_and_deduplicate_questions,
    validate_question_request,
)


def test_question_config_validation() -> None:
    settings = get_settings()

    with pytest.raises(QuestionValidationError, match="Target job role"):
        validate_question_request(
            QuestionGenerationRequest(
                resume_id="r1",
                target_role="   ",
                category="Technical",
                difficulty="Medium",
                question_count=3,
                duration_minutes=20,
            ),
            settings,
        )

    # Project-Based requires at least one project in the resume
    empty_proj_profile = CandidateProfile(projects=[])
    with pytest.raises(QuestionValidationError, match="at least one project"):
        build_generation_context(
            candidate_profile=empty_proj_profile,
            jd_record=None,
            request=QuestionGenerationRequest(
                resume_id="r1",
                target_role="Backend Intern",
                category="Project-Based",
                difficulty="Medium",
                question_count=3,
                duration_minutes=20,
            ),
        )


def test_quality_validation_and_duplicate_detection() -> None:
    settings = get_settings()
    guidance = InterviewerGuidance(
        interview_objective="Assess understanding.",
        evaluation_criteria=["Clear explanation"],
        follow_up_suggestions=["Ask about edge cases"],
        cognitive_level="Applying",
        adaptive_metadata=AdaptiveMetadata(adaptive_ready=True, difficulty_tier_numeric=2),
    )

    incomplete_coding = LLMGeneratedQuestion(
        question_text="Solve the array problem.",
        category="Coding",
        subcategory="Arrays",
        difficulty="Medium",
        question_type="Coding",
        source_context="general_knowledge",
        estimated_time_minutes=15,
        coding_spec=None,
        interviewer_guidance=guidance,
    )
    complete_coding = LLMGeneratedQuestion(
        question_text="Given an integer array nums and target, return indices of two numbers adding to target.",
        category="Coding",
        subcategory="Hash Map",
        difficulty="Easy",
        question_type="Coding",
        source_context="general_knowledge",
        estimated_time_minutes=15,
        coding_spec=CodingProblemSpec(
            problem_statement="Find two indices i != j such that nums[i] + nums[j] == target.",
            input_output_spec="Input: list[int] nums, int target. Output: list[int] of two indices.",
            constraints=["2 <= len(nums) <= 10^4"],
            example_test_cases=[
                CodingExampleCase(input="nums=[2,7,11,15], target=9", output="[0,1]", explanation="2+7=9")
            ],
            edge_cases=["Negative numbers", "Duplicate values"],
            expected_concepts=["Hash map O(n) time"],
        ),
        interviewer_guidance=guidance,
    )
    duplicate_coding = LLMGeneratedQuestion(
        question_text="Given an integer array nums and target, return indices of two numbers adding to target!",
        category="Coding",
        subcategory="Hash Map",
        difficulty="Easy",
        question_type="Coding",
        source_context="general_knowledge",
        estimated_time_minutes=15,
        coding_spec=complete_coding.coding_spec,
        interviewer_guidance=guidance,
    )

    valid = validate_and_deduplicate_questions(
        questions=[incomplete_coding, complete_coding, duplicate_coding],
        category="Coding",
        settings=settings,
        use_embedding_dedup=False,
    )
    assert len(valid) == 1
    assert valid[0].coding_spec is not None


def _seed_resume_and_jd() -> tuple[str, str]:
    """Create a realistic multi-project resume and JD analysis in PostgreSQL for live tests."""
    init_db()
    resume_id = str(uuid.uuid4())
    jd_id = str(uuid.uuid4())

    profile = CandidateProfile(
        personal_information=PersonalInformation(full_name="Ananya Iyer", email="ananya@example.com"),
        education=[
            EducationItem(
                degree="B.Tech Information Technology",
                institution="IIIT Allahabad",
                graduation_year="2025",
                cgpa_or_percentage="8.8",
                source_page=1,
            )
        ],
        skills=SkillsProfile(
            programming_languages=["Python", "SQL", "C++"],
            frameworks=["FastAPI", "Streamlit"],
            libraries=["SQLAlchemy", "Pydantic", "PyMuPDF"],
            databases=["PostgreSQL", "Redis"],
            ai_ml_genai_skills=["OpenAI API", "Prompt Engineering", "Structured Outputs"],
            developer_tools=["Docker", "Git"],
            other_technical_skills=["REST APIs"],
            soft_skills=[],
        ),
        projects=[
            ProjectItem(
                project_name="ClauseGuard GenAI",
                description="Built a contract clause analyzer using FastAPI, OpenAI API structured outputs, and PostgreSQL.",
                technologies_used=["Python", "FastAPI", "OpenAI API", "PostgreSQL", "Pydantic"],
                key_features=["PDF clause extraction", "Risk flagging with Pydantic schemas"],
                stated_contribution="Implemented prompt templates, OpenAI retry logic, and PostgreSQL persistence.",
                challenges_or_achievements=["Reduced malformed JSON responses to 0% using Pydantic schema validation."],
                source_page=1,
            ),
            ProjectItem(
                project_name="CachePulse Rate Limiter",
                description="Implemented a token-bucket API rate limiter middleware in Python and Redis.",
                technologies_used=["Python", "Redis", "FastAPI", "Docker"],
                key_features=["Per-IP sliding window", "Async middleware"],
                stated_contribution="Designed Redis Lua script for atomic counter updates.",
                source_page=1,
            ),
        ],
        experience=[
            ExperienceItem(
                company_name="FinStack Labs",
                role="Backend Engineering Intern",
                duration="May 2024 - Jul 2024",
                employment_details="Internship",
                responsibilities=["Built FastAPI microservices", "Optimized slow PostgreSQL joins using indexes"],
                source_page=1,
            )
        ],
    )

    jd_profile = JDExtractionProfile(
        required_skills=JDRequiredSkills(
            programming_languages=["Python"],
            frameworks=["FastAPI"],
            databases=["PostgreSQL"],
            ai_ml_genai_technologies=["OpenAI API", "Prompt Engineering"],
        ),
        preferred_skills=JDPreferredSkills(
            optional_technical_skills=["Docker"],
            preferred_tools=["Git"],
        ),
    )

    session = get_session_factory()()
    try:
        res_rec = ResumeRecord(
            id=resume_id,
            session_id="phase4-test-session",
            original_filename="ananya_test.pdf",
            file_path="storage/resumes/ananya_test.pdf",
            file_size_bytes=2048,
            file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            page_count=1,
            extracted_text="[Page 1]\nAnanya Iyer - ClauseGuard GenAI, CachePulse, FastAPI, PostgreSQL.",
            structured_profile=profile.model_dump(),
            processing_status="completed",
            llm_model="gpt-4o-mini",
        )
        jd_rec = JobDescriptionAnalysisRecord(
            id=jd_id,
            resume_id=resume_id,
            session_id="phase4-test-session",
            company_name="GenScale AI",
            job_title="GenAI Backend Intern",
            raw_jd_text="GenAI Backend Intern requiring Python, FastAPI, PostgreSQL, OpenAI API, Prompt Engineering.",
            jd_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
            extracted_jd_profile=jd_profile.model_dump(),
            match_score=86.5,
            matched_requirements=[
                {"skill": "Python", "evidence_status": "demonstrated"},
                {"skill": "FastAPI", "evidence_status": "demonstrated"},
                {"skill": "OpenAI API", "evidence_status": "demonstrated"},
            ],
            missing_or_weak_requirements=[],
            processing_status="completed",
            llm_model="gpt-4o-mini",
            embedding_model="text-embedding-3-small",
        )
        session.add(res_rec)
        session.flush()
        session.add(jd_rec)
        session.commit()
    finally:
        session.close()
    return resume_id, jd_id


def _cleanup_phase4_records(resume_id: str) -> None:
    session = get_session_factory()()
    try:
        res = session.get(ResumeRecord, resume_id)
        if res:
            session.delete(res)
        session.commit()
    finally:
        session.close()


def test_live_question_generation_scenarios(client: TestClient) -> None:
    """Live OpenAI + PostgreSQL integration tests for Phase 4 question generation."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live integration test.")

    resume_id, jd_id = _seed_resume_and_jd()
    try:
        # 1. Resume-only Technical questions
        tech_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "target_role": "Python Backend Intern",
                "category": "Technical",
                "difficulty": "Medium",
                "question_count": 3,
                "duration_minutes": 20,
                "session_id": "phase4-test-session",
            },
        )
        assert tech_resp.status_code == 201, tech_resp.text
        tech_data = tech_resp.json()
        assert tech_data["generation_status"] == "completed"
        assert tech_data["generated_question_count"] >= 1
        assert tech_data["questions"][0]["interviewer_guidance"] is None  # Hidden in candidate view
        print(
            f"\n[Technical Medium] tokens={tech_data['total_tokens']} latency_ms={tech_data['latency_ms']} "
            f"sample_q={tech_data['questions'][0]['question_text']}"
        )

        # 2. Resume + JD Project-Based deep questioning
        proj_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "jd_analysis_id": jd_id,
                "target_role": "GenAI Backend Intern",
                "category": "Project-Based",
                "difficulty": "Medium",
                "question_count": 3,
                "duration_minutes": 25,
                "session_id": "phase4-test-session",
            },
        )
        assert proj_resp.status_code == 201, proj_resp.text
        proj_data = proj_resp.json()
        assert proj_data["generated_question_count"] >= 1
        print(
            f"[Project-Based] tokens={proj_data['total_tokens']} latency_ms={proj_data['latency_ms']} "
            f"sample_q={proj_data['questions'][0]['question_text']}"
        )

        # 3. Coding question generation (complete CodingProblemSpec)
        coding_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "jd_analysis_id": jd_id,
                "target_role": "Python Backend Intern",
                "category": "Coding",
                "difficulty": "Medium",
                "question_count": 2,
                "duration_minutes": 30,
                "session_id": "phase4-test-session",
            },
        )
        assert coding_resp.status_code == 201, coding_resp.text
        coding_data = coding_resp.json()
        assert coding_data["generated_question_count"] >= 1
        first_code = coding_data["questions"][0]
        assert first_code["coding_spec"] is not None
        assert len(first_code["coding_spec"]["constraints"]) >= 1
        assert len(first_code["coding_spec"]["example_test_cases"]) >= 1
        print(
            f"[Coding Medium] tokens={coding_data['total_tokens']} latency_ms={coding_data['latency_ms']} "
            f"sample_q={first_code['question_text']}"
        )

        # 4. Hard Scenario-Based questions + guidance separation check
        hard_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "jd_analysis_id": jd_id,
                "target_role": "GenAI Backend Intern",
                "category": "Scenario-Based",
                "difficulty": "Hard",
                "question_count": 2,
                "duration_minutes": 20,
                "session_id": "phase4-test-session",
            },
        )
        assert hard_resp.status_code == 201, hard_resp.text
        hard_data = hard_resp.json()
        assert hard_data["questions"][0]["difficulty"] == "Hard"
        print(
            f"[Scenario-Based Hard] tokens={hard_data['total_tokens']} latency_ms={hard_data['latency_ms']} "
            f"sample_q={hard_data['questions'][0]['question_text']}"
        )

        # 5. List & Retrieve endpoints (candidate view vs include_guidance=true)
        list_resp = client.get("/api/v1/questions/sets", params={"resume_id": resume_id})
        assert list_resp.status_code == 200
        assert len(list_resp.json()) == 4

        candidate_detail = client.get(f"/api/v1/questions/sets/{hard_data['id']}")
        assert candidate_detail.status_code == 200
        assert candidate_detail.json()["questions"][0]["interviewer_guidance"] is None

        internal_detail = client.get(
            f"/api/v1/questions/sets/{hard_data['id']}",
            params={"include_guidance": "true"},
        )
        assert internal_detail.status_code == 200
        assert internal_detail.json()["questions"][0]["interviewer_guidance"] is not None
    finally:
        _cleanup_phase4_records(resume_id)
