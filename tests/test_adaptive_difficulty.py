"""Tests for Phase 7: Adaptive Difficulty Engine."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.question import (
    AdaptiveMetadata,
    InterviewerGuidance,
    LLMNonCodingQuestion,
    LLMNonCodingQuestionSetOutput,
)
from backend.app.schemas.resume import CandidateProfile, EducationItem, ProjectItem, SkillsProfile
from backend.app.services.adaptive_difficulty_service import (
    decide_next_difficulty,
    evaluate_and_select_next_question,
    get_reliable_category_evaluations,
    resolve_category_key,
)


def _settings(**overrides) -> Settings:
    defaults = dict(
        openai_api_key="sk-test-key",
        adaptive_increase_threshold=85.0,
        adaptive_decrease_threshold=60.0,
        adaptive_window_size=5,
        adaptive_min_evaluations=2,
        adaptive_min_confidence="medium",
        adaptive_initial_difficulty="Medium",
        adaptive_allow_dynamic_generation=True,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def test_step_wise_difficulty_transitions_and_bounds() -> None:
    cfg = _settings()

    # Strong Easy -> Medium (never Easy -> Hard directly)
    new_d, changed, avg, trend, _ = decide_next_difficulty("Easy", "Python", [86.0, 92.0], cfg)
    assert new_d == "Medium"
    assert changed is True

    # Strong Medium -> Hard
    new_d, changed, avg, trend, _ = decide_next_difficulty("Medium", "Python", [85.0, 91.0], cfg)
    assert new_d == "Hard"
    assert changed is True

    # Strong Hard -> stays Hard (cannot go above Hard)
    new_d, changed, _, _, _ = decide_next_difficulty("Hard", "Python", [90.0, 95.0], cfg)
    assert new_d == "Hard"
    assert changed is False

    # Weak Hard -> Medium (never Hard -> Easy directly)
    new_d, changed, _, _, _ = decide_next_difficulty("Hard", "SQL", [55.0, 45.0], cfg)
    assert new_d == "Medium"
    assert changed is True

    # Weak Medium -> Easy
    new_d, changed, _, _, _ = decide_next_difficulty("Medium", "SQL", [52.0, 40.0], cfg)
    assert new_d == "Easy"
    assert changed is True

    # Weak Easy -> stays Easy (cannot go below Easy)
    new_d, changed, _, _, _ = decide_next_difficulty("Easy", "SQL", [30.0, 20.0], cfg)
    assert new_d == "Easy"
    assert changed is False


def test_outlier_mixed_and_insufficient_history_maintain_difficulty() -> None:
    cfg = _settings()

    # Insufficient history (1 evaluation) -> maintain
    new_d, changed, _, trend, _ = decide_next_difficulty("Easy", "Python", [98.0], cfg)
    assert new_d == "Easy"
    assert changed is False
    assert trend == "insufficient_data"

    # One unusually high score + moderate score -> maintain
    new_d, changed, _, _, _ = decide_next_difficulty("Easy", "Python", [65.0, 99.0], cfg)
    assert new_d == "Easy"
    assert changed is False

    # One unusually low score + solid score -> maintain
    new_d, changed, _, _, _ = decide_next_difficulty("Hard", "SQL", [85.0, 30.0], cfg)
    assert new_d == "Hard"
    assert changed is False

    # Mixed oscillating scores -> maintain
    new_d, changed, _, trend, _ = decide_next_difficulty("Medium", "Backend", [95.0, 40.0, 90.0, 45.0], cfg)
    assert new_d == "Medium"
    assert changed is False
    assert trend == "mixed"


def _seed_adaptive_test_data(
    session_difficulty: str = "Adaptive",
    questions_spec: list[tuple[str, str, str]] | None = None,
) -> tuple[str, str, str, list[str]]:
    """Seed resume, question_set, questions, and session in PostgreSQL.

    questions_spec: list of (subcategory, related_skill, difficulty)
    Returns (resume_id, qset_id, session_id, question_ids).
    """
    init_db()
    resume_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    specs = questions_spec or [
        ("Python", "Python", "Easy"),
        ("Python", "Python", "Easy"),
        ("Python", "Python", "Medium"),
        ("SQL", "SQL", "Medium"),
    ]
    q_ids: list[str] = []

    profile = CandidateProfile(
        education=[EducationItem(degree="B.Tech CSE", institution="NIT", graduation_year="2025")],
        skills=SkillsProfile(programming_languages=["Python", "SQL"], frameworks=["FastAPI"]),
        projects=[
            ProjectItem(
                project_name="MockAPI",
                description="Built a FastAPI + PostgreSQL service.",
                technologies_used=["Python", "FastAPI", "PostgreSQL"],
                source_page=1,
            )
        ],
    )

    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id="phase7-test",
                original_filename="phase7.pdf",
                file_path="storage/resumes/phase7.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI PostgreSQL SQL.",
                structured_profile=profile.model_dump(),
                processing_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()

        db.add(
            QuestionSetRecord(
                id=qset_id,
                resume_id=resume_id,
                session_id="phase7-test",
                target_role="Backend Intern",
                category="Technical",
                difficulty=session_difficulty,
                requested_question_count=len(specs),
                duration_minutes=30,
                generation_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()

        for idx, (subcat, skill, diff) in enumerate(specs, start=1):
            qid = str(uuid.uuid4())
            q_ids.append(qid)
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=f"Question {idx}: Explain {skill} concept at {diff} level.",
                    category="Technical",
                    subcategory=subcat,
                    difficulty=diff,
                    question_type="Conceptual",
                    related_skill=skill,
                    source_context="resume",
                    estimated_time_minutes=5,
                    interviewer_guidance={
                        "interview_objective": f"Test {skill}",
                        "evaluation_criteria": [f"Hidden criterion for {skill}"],
                        "follow_up_suggestions": ["Follow up"],
                        "cognitive_level": "Understanding",
                        "adaptive_metadata": {"adaptive_ready": True, "difficulty_tier_numeric": 2},
                    },
                )
            )
        db.flush()

        db.add(
            InterviewSessionRecord(
                id=session_id,
                candidate_session_id="phase7-test",
                question_set_id=qset_id,
                resume_id=resume_id,
                target_role="Backend Intern",
                category="Technical",
                difficulty=session_difficulty,
                communication_mode="text",
                status="IN_PROGRESS",
                current_question_position=1,
                total_questions=len(specs),
                duration_minutes=30,
            )
        )
        db.commit()
    finally:
        db.close()

    return resume_id, qset_id, session_id, q_ids


def _add_answer_and_eval(
    session_id: str,
    question_id: str,
    score: float | None,
    status: str = "completed",
    confidence: str = "high",
) -> None:
    db = get_session_factory()()
    try:
        ans_id = str(uuid.uuid4())
        db.add(
            InterviewAnswerRecord(
                id=ans_id,
                session_id=session_id,
                question_id=question_id,
                answer_content="Candidate answer",
                submission_status="submitted",
            )
        )
        db.flush()
        db.add(
            AnswerEvaluationRecord(
                id=str(uuid.uuid4()),
                answer_id=ans_id,
                question_id=question_id,
                session_id=session_id,
                overall_score=score,
                evaluation_confidence=confidence,
                evaluation_status=status,
                attempt_count=1,
            )
        )
        db.commit()
    finally:
        db.close()


def _cleanup_phase7(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def test_failed_and_low_confidence_evals_ignored_and_categories_independent() -> None:
    resume_id, qset_id, session_id, q_ids = _seed_adaptive_test_data(
        session_difficulty="Adaptive",
        questions_spec=[
            ("Python", "Python", "Easy"),
            ("Python", "Python", "Easy"),
            ("SQL", "SQL", "Medium"),
            ("SQL", "SQL", "Medium"),
            ("Python", "Python", "Medium"),
        ],
    )
    cfg = _settings(adaptive_initial_difficulty="Easy")
    try:
        # 2 strong Python evals + 1 failed Python eval + 1 low-confidence Python eval
        _add_answer_and_eval(session_id, q_ids[0], 90.0, status="completed", confidence="high")
        _add_answer_and_eval(session_id, q_ids[1], 92.0, status="completed", confidence="high")
        # 2 weak SQL evals
        _add_answer_and_eval(session_id, q_ids[2], 40.0, status="completed", confidence="high")
        _add_answer_and_eval(session_id, q_ids[3], 45.0, status="completed", confidence="medium")

        db = get_session_factory()()
        try:
            # Verify failed & low-confidence filtering
            py_evals = get_reliable_category_evaluations(db, session_id, "Python", cfg)
            sql_evals = get_reliable_category_evaluations(db, session_id, "SQL", cfg)
            assert len(py_evals) == 2
            assert len(sql_evals) == 2

            # Python adapts up (Easy -> Medium) and reuses q_ids[4] (Medium Python)
            sess = db.get(InterviewSessionRecord, session_id)
            py_q = db.get(GeneratedQuestionRecord, q_ids[1])
            next_q, decision = evaluate_and_select_next_question(db, sess, py_q, cfg)
            assert decision is not None
            assert decision.category == "Python"
            assert decision.new_difficulty == "Medium"
            assert decision.difficulty_changed is True
            assert decision.source_strategy == "reused_from_set"
            assert next_q is not None
            assert next_q.id == q_ids[4]

            # SQL adapts independently (stays Easy or steps down) without being affected by Python's 90+ scores
            sql_q = db.get(GeneratedQuestionRecord, q_ids[3])
            _, sql_dec = evaluate_and_select_next_question(
                db, sess, sql_q, _settings(adaptive_initial_difficulty="Medium")
            )
            assert sql_dec is not None
            assert sql_dec.category == "SQL"
            assert sql_dec.new_difficulty == "Easy"
            assert sql_dec.difficulty_changed is True
        finally:
            db.close()
    finally:
        _cleanup_phase7(resume_id)


def test_fixed_difficulty_modes_never_change() -> None:
    for fixed in ("Easy", "Medium", "Hard"):
        resume_id, _, session_id, q_ids = _seed_adaptive_test_data(session_difficulty=fixed)
        try:
            _add_answer_and_eval(session_id, q_ids[0], 98.0, status="completed", confidence="high")
            _add_answer_and_eval(session_id, q_ids[1], 99.0, status="completed", confidence="high")
            db = get_session_factory()()
            try:
                sess = db.get(InterviewSessionRecord, session_id)
                q1 = db.get(GeneratedQuestionRecord, q_ids[1])
                next_q, dec = evaluate_and_select_next_question(db, sess, q1, _settings())
                assert next_q is None
                assert dec is None
            finally:
                db.close()
        finally:
            _cleanup_phase7(resume_id)


def test_dynamic_phase4_generation_when_target_difficulty_missing_and_api_endpoints(client: TestClient) -> None:
    # Question set only has Easy Python questions; when Python steps up to Medium, Phase 4 generates one!
    resume_id, qset_id, session_id, q_ids = _seed_adaptive_test_data(
        session_difficulty="Adaptive",
        questions_spec=[
            ("Python", "Python", "Easy"),
            ("Python", "Python", "Easy"),
            ("Python", "Python", "Easy"),
        ],
    )
    cfg = _settings(adaptive_initial_difficulty="Easy")

    fake_q = LLMNonCodingQuestion(
        question_text="Explain how Python's GIL impacts CPU-bound vs I/O-bound concurrency in FastAPI.",
        category="Technical",
        subcategory="Python",
        difficulty="Medium",
        question_type="Conceptual",
        related_skill="Python",
        related_concept="GIL & Concurrency",
        source_context="resume",
        source_evidence="Python & FastAPI on resume",
        estimated_time_minutes=6,
        interviewer_guidance=InterviewerGuidance(
            interview_objective="Check concurrency depth.",
            evaluation_criteria=["Secret criterion: GIL release on I/O"],
            follow_up_suggestions=["Ask about multiprocessing"],
            cognitive_level="Analyzing",
            adaptive_metadata=AdaptiveMetadata(adaptive_ready=True, difficulty_tier_numeric=2),
        ),
    )
    fake_out = LLMNonCodingQuestionSetOutput(
        distribution_rationale="Generated Medium Python question.",
        questions=[fake_q],
    )

    class _FakeCompletions:
        def parse(self, **kwargs):
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(parsed=fake_out, refusal=None), finish_reason="stop")],
                usage=SimpleNamespace(prompt_tokens=100, completion_tokens=80, total_tokens=180),
            )

    fake_openai = SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))

    try:
        _add_answer_and_eval(session_id, q_ids[0], 90.0, status="completed", confidence="high")
        _add_answer_and_eval(session_id, q_ids[1], 92.0, status="completed", confidence="high")

        db = get_session_factory()()
        try:
            sess = db.get(InterviewSessionRecord, session_id)
            q2 = db.get(GeneratedQuestionRecord, q_ids[1])
            next_q, dec = evaluate_and_select_next_question(
                db, sess, q2, cfg, openai_client=fake_openai
            )
            assert dec is not None
            assert dec.new_difficulty == "Medium"
            assert dec.source_strategy == "generated_phase4"
            assert next_q is not None
            assert next_q.difficulty == "Medium"
            assert next_q.id not in q_ids
            assert next_q.interviewer_guidance["evaluation_criteria"] == ["Secret criterion: GIL release on I/O"]
        finally:
            db.close()

        # Verify Phase 7 API endpoints
        status_resp = client.get(f"/api/v1/adaptive/sessions/{session_id}")
        assert status_resp.status_code == 200
        assert status_resp.json()["adaptive_enabled"] is True
        assert status_resp.json()["current_difficulty"] == "Medium"

        cat_resp = client.get(f"/api/v1/adaptive/sessions/{session_id}/categories")
        assert cat_resp.status_code == 200
        assert cat_resp.json()[0]["category"] == "Python"

        hist_resp = client.get(f"/api/v1/adaptive/sessions/{session_id}/history")
        assert hist_resp.status_code == 200
        assert len(hist_resp.json()) == 1
        assert hist_resp.json()[0]["difficulty_changed"] is True

        trend_resp = client.get(
            f"/api/v1/adaptive/sessions/{session_id}/trend",
            params={"category": "Python"},
        )
        assert trend_resp.status_code == 200
        assert trend_resp.json()["recent_scores"] == [90.0, 92.0]
        assert trend_resp.json()["average_score"] == 91.0

        # Unknown session returns 404
        assert client.get("/api/v1/adaptive/sessions/nonexistent-id").status_code == 404
    finally:
        _cleanup_phase7(resume_id)
