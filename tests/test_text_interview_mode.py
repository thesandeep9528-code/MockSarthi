"""Tests for Phase 9: Complete Text Interview Mode."""

from datetime import datetime, timedelta, timezone
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewSessionEventRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.evaluation import (
    AnswerEvaluationResponse,
    DimensionScores,
    EvaluationFeedback,
)
from backend.app.schemas.interview import LLMInterviewerTurnOutput, SubmitAnswerRequest
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.interview.controller import start_interview, submit_candidate_answer
from backend.app.services.interview.report_service import compute_session_timer


def _seed_resume_and_qset(
    *,
    session_owner: str = "phase9-owner",
    category: str = "Mixed",
    difficulty: str = "Medium",
    question_count: int = 2,
    duration_minutes: int = 15,
) -> tuple[str, str, list[str]]:
    init_db()
    resume_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    q_ids: list[str] = []

    profile = CandidateProfile(
        education=[EducationItem(degree="B.Tech CSE", institution="NIT", graduation_year="2025")],
        skills=SkillsProfile(
            programming_languages=["Python", "SQL"],
            frameworks=["FastAPI"],
            ai_ml_genai_skills=["OpenAI API"],
        ),
        projects=[
            ProjectItem(
                project_name="MockAPI",
                description="Built a FastAPI + PostgreSQL REST service.",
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
                session_id=session_owner,
                original_filename="phase9.pdf",
                file_path="storage/resumes/phase9.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI PostgreSQL MockAPI.",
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
                jd_analysis_id=None,
                session_id=session_owner,
                target_role="Backend / GenAI Intern",
                category=category,
                difficulty=difficulty,
                requested_question_count=question_count,
                duration_minutes=duration_minutes,
                generation_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()
        for idx in range(1, question_count + 1):
            qid = str(uuid.uuid4())
            q_ids.append(qid)
            q_cat = "Technical" if idx % 2 == 1 else "Project-Based"
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=(
                        f"Question {idx}: Explain how you handled database transactions in MockAPI."
                        if q_cat == "Project-Based"
                        else f"Question {idx}: How does FastAPI dependency injection work?"
                    ),
                    category=q_cat,
                    subcategory="FastAPI" if q_cat == "Technical" else "MockAPI",
                    difficulty=difficulty if difficulty != "Adaptive" else "Medium",
                    question_type="conceptual" if q_cat == "Technical" else "project_deep_dive",
                    related_skill="FastAPI" if q_cat == "Technical" else "PostgreSQL",
                    related_concept="Dependency Injection" if q_cat == "Technical" else "ACID Transactions",
                    source_context="resume",
                    source_evidence="MockAPI project",
                    estimated_time_minutes=4,
                    coding_spec=None,
                    interviewer_guidance={
                        "interview_objective": "Assess practical backend understanding.",
                        "expected_answer_criteria": ["SECRET_HIDDEN_CRITERIA_DO_NOT_LEAK"],
                        "follow_up_suggestions": ["Ask about rollback handling."],
                    },
                )
            )
        db.commit()
    finally:
        db.close()
    return resume_id, qset_id, q_ids


def _cleanup_resume(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def _mock_interviewer_turn(*args, **kwargs):
    return (
        LLMInterviewerTurnOutput(
            acknowledgement="Understood, thank you.",
            interviewer_message="Thank you. Let's proceed to the next question.",
        ),
        42,
        110,
    )


def _mock_evaluation(
    db,
    *,
    session_id: str,
    answer_id: str,
    question_id: str | None = None,
    overall_score: float = 82.0,
    **kwargs,
) -> AnswerEvaluationResponse:
    from backend.app.models.interview import InterviewAnswerRecord
    from backend.app.services.evaluation.service import get_evaluation_by_answer
    if question_id is None:
        ans_rec = db.get(InterviewAnswerRecord, answer_id)
        question_id = ans_rec.question_id if ans_rec else str(uuid.uuid4())
    eval_id = str(uuid.uuid4())
    dims = DimensionScores(
        technical_accuracy=overall_score,
        conceptual_understanding=overall_score,
        problem_solving_and_reasoning=overall_score - 2,
        completeness=overall_score - 4,
        communication_clarity=overall_score + 2,
    )
    fb = EvaluationFeedback(
        summary="Solid explanation covering core concepts.",
        strengths=["Clear explanation of FastAPI/DB concepts."],
        incorrect_statements=[],
        missing_concepts=["Mention connection pool sizing."],
        improvement_suggestions=["Add concrete error-handling examples."],
        expected_answer_points=["Dependency lifecycle", "Session rollback"],
        ideal_answer="An ideal answer explains Depends() and session lifecycle.",
        evidence_and_reasoning="Candidate covered the main mechanism accurately.",
    )
    rec = AnswerEvaluationRecord(
        id=eval_id,
        session_id=session_id,
        answer_id=answer_id,
        question_id=question_id,
        overall_score=overall_score,
        dimension_scores=dims.model_dump(),
        feedback=fb.model_dump(),
        evaluation_confidence="high",
        evaluation_status="completed",
        model_name="gpt-4o-mini",
        total_tokens=55,
        latency_ms=120.0,
    )
    db.add(rec)
    db.commit()
    return get_evaluation_by_answer(db, answer_id=answer_id, session_id=session_id)


def test_mixed_category_and_feedback_mode_visibility(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify simulation hides per-turn evaluation while practice shows it, and report works without leaking hidden criteria."""
    monkeypatch.setattr(
        "backend.app.services.interview.controller.generate_interviewer_turn",
        _mock_interviewer_turn,
    )
    monkeypatch.setattr(
        "backend.app.services.interview.controller.evaluate_submitted_answer",
        _mock_evaluation,
    )

    resume_id, qset_id, q_ids = _seed_resume_and_qset(category="Mixed", question_count=2)
    try:
        # 1. Simulation mode
        sim_resp = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "simulation",
                "enable_followups": False,
                "candidate_session_id": "phase9-owner",
            },
        )
        assert sim_resp.status_code == 201, sim_resp.text
        sim_id = sim_resp.json()["id"]
        assert sim_resp.json()["feedback_mode"] == "simulation"

        start_resp = client.post(f"/api/v1/interviews/sessions/{sim_id}/start")
        assert start_resp.status_code == 200, start_resp.text
        assert start_resp.json()["timer"] is not None

        ans_sim = client.post(
            f"/api/v1/interviews/sessions/{sim_id}/answer",
            json={
                "question_id": q_ids[0],
                "answer_text": "FastAPI Depends resolves sub-dependencies per request and cleans up generators.",
                "input_source": "text",
            },
        )
        assert ans_sim.status_code == 200, ans_sim.text
        # Simulation mode MUST hide per-turn evaluation in the turn response
        assert ans_sim.json()["evaluation"] is None

        # Answer Q2 to complete simulation
        ans_sim_2 = client.post(
            f"/api/v1/interviews/sessions/{sim_id}/answer",
            json={
                "question_id": q_ids[1],
                "answer_text": "I wrapped writes in SQLAlchemy session commits with rollback on SQLAlchemyError.",
                "input_source": "text",
            },
        )
        assert ans_sim_2.status_code == 200, ans_sim_2.text
        assert ans_sim_2.json()["session"]["status"] == "COMPLETED"

        # Final report must contain aggregated evaluations and NEVER leak hidden criteria
        rep_resp = client.get(
            f"/api/v1/interviews/sessions/{sim_id}/report",
            params={"candidate_session_id": "phase9-owner"},
        )
        assert rep_resp.status_code == 200, rep_resp.text
        rep = rep_resp.json()
        assert rep["session"]["id"] == sim_id
        assert rep["overall_score"] == 82.0
        assert rep["has_sufficient_evaluations"] is True
        assert rep["answered_original_questions"] == 2
        assert "SECRET_HIDDEN_CRITERIA_DO_NOT_LEAK" not in rep_resp.text

        # 2. Practice mode
        prac_resp = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "practice",
                "enable_followups": False,
                "candidate_session_id": "phase9-owner",
            },
        )
        assert prac_resp.status_code == 201
        prac_id = prac_resp.json()["id"]
        assert client.post(f"/api/v1/interviews/sessions/{prac_id}/start").status_code == 200

        ans_prac = client.post(
            f"/api/v1/interviews/sessions/{prac_id}/answer",
            json={
                "question_id": q_ids[0],
                "answer_text": "FastAPI Depends handles dependency injection cleanly.",
                "input_source": "text",
            },
        )
        assert ans_prac.status_code == 200, ans_prac.text
        assert ans_prac.json()["evaluation"] is not None
        assert ans_prac.json()["evaluation"]["overall_score"] == 82.0
    finally:
        _cleanup_resume(resume_id)


def test_server_side_timer_pause_resume_and_expiration(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify server-side timer excludes paused time and auto-completes expired sessions safely."""
    monkeypatch.setattr(
        "backend.app.services.interview.controller.generate_interviewer_turn",
        _mock_interviewer_turn,
    )

    resume_id, qset_id, q_ids = _seed_resume_and_qset(duration_minutes=1, question_count=2)
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "simulation",
                "enable_followups": False,
                "candidate_session_id": "phase9-timer",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        t1 = client.get(f"/api/v1/interviews/sessions/{sid}/timer").json()
        assert t1["duration_minutes"] == 1
        assert t1["is_expired"] is False

        # Simulate started_at 40s ago, with a 25s pause -> net elapsed = 15s (not expired)
        now = datetime.now(timezone.utc)
        db = get_session_factory()()
        try:
            rec = db.get(InterviewSessionRecord, sid)
            assert rec is not None
            rec.started_at = now - timedelta(seconds=40)
            db.add(
                InterviewSessionEventRecord(
                    id=str(uuid.uuid4()),
                    session_id=sid,
                    event_type="INTERVIEW_PAUSED",
                    created_at=now - timedelta(seconds=30),
                )
            )
            db.add(
                InterviewSessionEventRecord(
                    id=str(uuid.uuid4()),
                    session_id=sid,
                    event_type="INTERVIEW_RESUMED",
                    created_at=now - timedelta(seconds=5),
                )
            )
            db.commit()
            db.refresh(rec)
            timer_paused = compute_session_timer(db, rec, now=now)
            assert timer_paused.elapsed_seconds == 15
            assert timer_paused.remaining_seconds == 45
            assert timer_paused.is_expired is False

            # Now move started_at 120s ago -> net elapsed = 95s >= 60s -> expired!
            rec.started_at = now - timedelta(seconds=120)
            db.commit()
        finally:
            db.close()

        t_exp = client.get(f"/api/v1/interviews/sessions/{sid}/timer").json()
        assert t_exp["is_expired"] is True
        assert t_exp["remaining_seconds"] == 0

        # Submitting an answer after expiration must safely finalize session as COMPLETED
        ans_exp = client.post(
            f"/api/v1/interviews/sessions/{sid}/answer",
            json={
                "question_id": q_ids[0],
                "answer_text": "Late answer after timer expiry.",
                "input_source": "text",
            },
        )
        assert ans_exp.status_code == 409
        sess_after = client.get(f"/api/v1/interviews/sessions/{sid}").json()
        assert sess_after["status"] == "COMPLETED"
    finally:
        _cleanup_resume(resume_id)


def test_page_refresh_recovery_ownership_and_comparison(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify page-refresh state recovery, 403 ownership isolation, and multi-session comparison."""
    monkeypatch.setattr(
        "backend.app.services.interview.controller.generate_interviewer_turn",
        _mock_interviewer_turn,
    )
    monkeypatch.setattr(
        "backend.app.services.interview.controller.evaluate_submitted_answer",
        _mock_evaluation,
    )

    resume_id, qset_id, q_ids = _seed_resume_and_qset(session_owner="owner-a", question_count=2)
    try:
        s1 = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "simulation",
                "enable_followups": False,
                "candidate_session_id": "owner-a",
            },
        ).json()["id"]
        assert client.post(f"/api/v1/interviews/sessions/{s1}/start").status_code == 200
        assert (
            client.post(
                f"/api/v1/interviews/sessions/{s1}/answer",
                json={"question_id": q_ids[0], "answer_text": "Answer 1", "input_source": "text"},
            ).status_code
            == 200
        )

        # Simulate page refresh: owner-a recovers active question, history, progress, timer
        assert client.get(f"/api/v1/interviews/sessions/{s1}", params={"candidate_session_id": "owner-a"}).status_code == 200
        assert client.get(f"/api/v1/interviews/sessions/{s1}/current-question").json()["id"] == q_ids[1]
        assert len(client.get(f"/api/v1/interviews/sessions/{s1}/history", params={"candidate_session_id": "owner-a"}).json()) == 3

        # Wrong owner is rejected with 403
        assert client.get(f"/api/v1/interviews/sessions/{s1}", params={"candidate_session_id": "other-user"}).status_code == 403
        assert client.get(f"/api/v1/interviews/sessions/{s1}/report", params={"candidate_session_id": "other-user"}).status_code == 403

        # Complete s1 and create+complete s2 for comparison
        assert client.post(f"/api/v1/interviews/sessions/{s1}/end", json={"cancel": False}).status_code == 200

        s2 = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "practice",
                "enable_followups": False,
                "candidate_session_id": "owner-a",
            },
        ).json()["id"]
        assert client.post(f"/api/v1/interviews/sessions/{s2}/start").status_code == 200
        assert client.post(f"/api/v1/interviews/sessions/{s2}/end", json={"cancel": False}).status_code == 200

        cmp_resp = client.get(
            "/api/v1/interviews/sessions/compare",
            params={"session_ids": [s1, s2], "candidate_session_id": "owner-a"},
        )
        assert cmp_resp.status_code == 200, cmp_resp.text
        cmp_items = cmp_resp.json()["sessions"]
        assert len(cmp_items) == 2
        assert {item["session_id"] for item in cmp_items} == {s1, s2}
    finally:
        _cleanup_resume(resume_id)


def test_rolling_context_summary_updates_beyond_window() -> None:
    """Verify rolling context_summary summarizes older turns without extra LLM calls."""
    from backend.app.services.interview.conversation_manager import (
        append_message,
        update_rolling_context_summary,
    )

    resume_id, qset_id, q_ids = _seed_resume_and_qset(question_count=2)
    db = get_session_factory()()
    try:
        sess = InterviewSessionRecord(
            id=str(uuid.uuid4()),
            candidate_session_id="summary-test",
            question_set_id=qset_id,
            resume_id=resume_id,
            target_role="Backend Intern",
            category="Technical",
            difficulty="Medium",
            communication_mode="text",
            status="IN_PROGRESS",
            current_question_position=1,
            total_questions=2,
            duration_minutes=15,
        )
        db.add(sess)
        db.commit()

        for i in range(1, 6):
            append_message(db, sess.id, "interviewer", f"Question turn {i}", q_ids[0])
            append_message(db, sess.id, "candidate", f"Candidate answer turn {i}", q_ids[0])
        db.commit()

        summary = update_rolling_context_summary(db, sess.id, window_turns=4)
        assert summary is not None
        assert "[Q#1]" in summary
        assert "[A#2]" in summary
    finally:
        db.close()
        _cleanup_resume(resume_id)


def test_live_phase9_text_interview_end_to_end(client: TestClient) -> None:
    """Live end-to-end Phase 9 test using real OpenAI API and PostgreSQL."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 9 test.")

    resume_id, _, _ = _seed_resume_and_qset(category="Mixed", question_count=2)
    try:
        q_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "target_role": "Python Backend Intern",
                "category": "Mixed",
                "difficulty": "Medium",
                "question_count": 2,
                "duration_minutes": 15,
                "session_id": "phase9-live",
            },
        )
        assert q_resp.status_code == 201, q_resp.text
        qset_id = q_resp.json()["id"]

        sess_resp = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "text",
                "feedback_mode": "simulation",
                "enable_followups": False,
                "candidate_session_id": "phase9-live",
            },
        )
        assert sess_resp.status_code == 201, sess_resp.text
        sid = sess_resp.json()["id"]

        start_resp = client.post(f"/api/v1/interviews/sessions/{sid}/start")
        assert start_resp.status_code == 200, start_resp.text
        first_q_id = start_resp.json()["active_question"]["id"]

        ans_resp = client.post(
            f"/api/v1/interviews/sessions/{sid}/answer",
            json={
                "question_id": first_q_id,
                "answer_text": (
                    "In MockAPI I used SQLAlchemy sessions with FastAPI Depends, "
                    "committing on success and rolling back on exceptions to keep PostgreSQL consistent."
                ),
                "input_source": "text",
            },
        )
        assert ans_resp.status_code == 200, ans_resp.text
        assert ans_resp.json()["evaluation"] is None  # hidden in simulation mode

        end_resp = client.post(f"/api/v1/interviews/sessions/{sid}/end", json={"cancel": False})
        assert end_resp.status_code == 200, end_resp.text

        rep_resp = client.get(
            f"/api/v1/interviews/sessions/{sid}/report",
            params={"candidate_session_id": "phase9-live"},
        )
        assert rep_resp.status_code == 200, rep_resp.text
        rep = rep_resp.json()
        assert rep["session"]["id"] == sid
        assert rep["answered_original_questions"] == 1
    finally:
        _cleanup_resume(resume_id)
