"""Focused tests for Phase 17: AI Personalization & Continuous Learning Engine."""

import uuid
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from backend.app.core.config import get_settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.personalization import (
    CandidatePersonalizationProfileRecord,
    PersonalizationMemoryRecord,
    PreparationPlanRecord,
    TopicRetentionRecord,
)
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.prompts.question_prompt import build_question_generation_prompts
from backend.app.services.personalization_service import (
    get_question_personalization_context,
    on_interview_completed,
)


def _seed_candidate_history(owner: str) -> tuple[str, list[str]]:
    init_db()
    db = get_session_factory()()
    now = datetime.now(timezone.utc)
    resume_id = str(uuid.uuid4())
    jd_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    s1_id = str(uuid.uuid4())
    s2_id = str(uuid.uuid4())

    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id=owner,
                original_filename="candidate_p17.pdf",
                file_path=f"storage/resumes/{resume_id}.pdf",
                file_size_bytes=2048,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="Python FastAPI PostgreSQL RAG project",
                structured_profile={
                    "skills": {
                        "programming_languages": ["Python", "SQL"],
                        "frameworks": ["FastAPI"],
                        "ai_ml_genai_skills": ["RAG", "Embeddings"],
                    },
                    "projects": [{"project_name": "MockSarthi RAG Assistant"}],
                    "experience": [],
                },
                processing_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()
        db.add(
            JobDescriptionAnalysisRecord(
                id=jd_id,
                resume_id=resume_id,
                session_id=owner,
                company_name="Acme AI",
                job_title="GenAI Engineer Intern",
                raw_jd_text="Looking for Python, FastAPI, RAG, Embeddings, and Vector Search experience.",
                jd_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                extracted_jd_profile={
                    "company_name": "Acme AI",
                    "job_title": "GenAI Engineer Intern",
                    "required_skills": {
                        "programming_languages": ["Python"],
                        "ai_ml_genai_skills": ["RAG", "Embeddings", "Vector Search"],
                    },
                },
                missing_or_weak_requirements=[
                    {"requirement": "Vector Search", "status": "missing"}
                ],
                processing_status="completed",
            )
        )
        db.flush()
        db.add(
            QuestionSetRecord(
                id=qset_id,
                resume_id=resume_id,
                jd_analysis_id=jd_id,
                target_role="GenAI Engineer Intern",
                category="Mixed",
                difficulty="Adaptive",
                requested_question_count=4,
                duration_minutes=20,
                generation_status="completed",
            )
        )
        db.flush()
        q_specs = [
            ("Python", "Python", "Explain Python GIL and async FastAPI.", 90.0, 88.0),
            ("SQL", "SQL Joins", "Difference between INNER and LEFT JOIN?", 52.0, 58.0),
            ("Technical", "Embeddings", "How do cosine similarity embeddings work?", 50.0, 82.0),
            ("Technical", "Caching", "How to handle Redis cache invalidation?", 82.0, 54.0),
        ]
        q_ids: list[str] = []
        for idx, (cat, skill, text, _, _) in enumerate(q_specs, start=1):
            qid = str(uuid.uuid4())
            q_ids.append(qid)
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=text,
                    category=cat,
                    subcategory=skill,
                    difficulty="Medium",
                    question_type="Conceptual",
                    related_skill=skill,
                    related_concept=skill,
                    source_context="resume",
                    estimated_time_minutes=5,
                    interviewer_guidance={"interview_objective": "Test depth"},
                )
            )
        db.flush()

        for s_idx, (sid, offset_hrs) in enumerate([(s1_id, 4), (s2_id, 1)]):
            db.add(
                InterviewSessionRecord(
                    id=sid,
                    candidate_session_id=owner,
                    resume_id=resume_id,
                    jd_analysis_id=jd_id,
                    question_set_id=qset_id,
                    target_role="GenAI Engineer Intern",
                    category="Mixed",
                    difficulty="Adaptive",
                    communication_mode="text",
                    current_question_position=4,
                    total_questions=4,
                    duration_minutes=20,
                    status="COMPLETED",
                    created_at=now - timedelta(hours=offset_hrs),
                    ended_at=now - timedelta(hours=offset_hrs - 1),
                )
            )
            db.flush()
            for q_idx, qid in enumerate(q_ids):
                score = q_specs[q_idx][3] if s_idx == 0 else q_specs[q_idx][4]
                aid = str(uuid.uuid4())
                db.add(
                    InterviewAnswerRecord(
                        id=aid,
                        session_id=sid,
                        question_id=qid,
                        answer_content=f"Candidate answer {s_idx}-{q_idx}",
                        submission_status="submitted",
                        submitted_at=now - timedelta(hours=offset_hrs, minutes=10 - q_idx),
                    )
                )
                db.flush()
                db.add(
                    AnswerEvaluationRecord(
                        id=str(uuid.uuid4()),
                        answer_id=aid,
                        question_id=qid,
                        session_id=sid,
                        overall_score=score,
                        dimension_scores={
                            "technical_accuracy": score,
                            "conceptual_understanding": score,
                            "problem_solving_and_reasoning": score,
                            "completeness": score,
                            "communication_clarity": score,
                        },
                        feedback={
                            "missing_concepts": ["Join edge cases"] if score < 65 else [],
                            "incorrect_statements": ["Confused LEFT JOIN with CROSS JOIN"] if q_idx == 1 else [],
                        },
                        evaluation_confidence="high",
                        evaluation_status="completed",
                        created_at=now - timedelta(hours=offset_hrs, minutes=9 - q_idx),
                    )
                )
        db.commit()
    finally:
        db.close()
    return resume_id, [s1_id, s2_id]


def _cleanup(owner: str, resume_id: str | None = None) -> None:
    db = get_session_factory()()
    try:
        db.execute(delete(PreparationPlanRecord).where(PreparationPlanRecord.candidate_session_id == owner))
        db.execute(delete(TopicRetentionRecord).where(TopicRetentionRecord.candidate_session_id == owner))
        db.execute(delete(PersonalizationMemoryRecord).where(PersonalizationMemoryRecord.candidate_session_id == owner))
        db.execute(
            delete(CandidatePersonalizationProfileRecord).where(
                CandidatePersonalizationProfileRecord.candidate_session_id == owner
            )
        )
        if resume_id:
            res = db.get(ResumeRecord, resume_id)
            if res:
                db.delete(res)
        db.commit()
    finally:
        db.close()


def test_new_candidate_with_no_history(client: TestClient) -> None:
    """New candidate with no interviews/resume/JD gets honest empty personalization."""
    owner = f"p17-empty-{uuid.uuid4().hex[:6]}"
    try:
        resp = client.get("/api/v1/personalization/profile", params={"candidate_session_id": owner})
        assert resp.status_code == 200
        data = resp.json()
        assert data["has_sufficient_history"] is False
        assert data["completed_interviews"] == 0
        assert data["strongest_topics"] == []
        assert data["weakest_topics"] == []
    finally:
        _cleanup(owner)


def test_personalization_memory_retention_recommendations_plan_and_isolation(client: TestClient) -> None:
    """Verify full Phase 17 loop: profile, deduplicated memory, retention, JD recs, plan, question ctx & isolation."""
    owner = f"p17-user-{uuid.uuid4().hex[:6]}"
    resume_id, session_ids = _seed_candidate_history(owner)
    db = get_session_factory()()
    try:
        settings = get_settings()
        s2 = db.get(InterviewSessionRecord, session_ids[1])
        assert s2 is not None

        # 1. Trigger continuous loop twice for same session -> duplicate memory prevented
        on_interview_completed(db, settings, s2)
        on_interview_completed(db, settings, s2)

        mem_rows = db.execute(
            select(PersonalizationMemoryRecord).where(
                PersonalizationMemoryRecord.candidate_session_id == owner
            )
        ).scalars().all()
        assert len(mem_rows) >= 3
        mistake_rows = [m for m in mem_rows if m.memory_category == "mistake"]
        assert all(m.occurrence_count == 1 for m in mistake_rows)

        # 2. Profile strengths, weaknesses, and retention states
        prof = client.get("/api/v1/personalization/profile", params={"candidate_session_id": owner}).json()
        assert prof["has_sufficient_history"] is True
        assert "Python" in prof["strongest_topics"]
        assert "SQL" in prof["weakest_topics"]
        assert "Embeddings" in prof["improving_topics"]
        assert "Caching" in prof["topics_requiring_reassessment"]

        # 3. Learning history & reassessments endpoint
        reassess = client.get("/api/v1/personalization/reassessments", params={"candidate_session_id": owner}).json()
        assert any(r["topic_name"] == "Caching" and r["retention_status"] == "Needs Reassessment" for r in reassess)

        # 4. JD-based + weakness recommendations
        recs = client.get("/api/v1/personalization/recommendations", params={"candidate_session_id": owner}).json()
        rec_topics = [r["topic"] for r in recs]
        assert "SQL" in rec_topics
        assert "Vector Search" in rec_topics

        # 5. Daily plan respects available time & task status isolation
        plan = client.post(
            "/api/v1/personalization/plan",
            json={
                "candidate_session_id": owner,
                "target_role": "GenAI Engineer Intern",
                "daily_minutes": 35,
                "preferred_duration_minutes": 20,
                "preparation_focus": "Weaknesses",
            },
        ).json()
        assert plan["total_planned_minutes"] <= 35
        assert len(plan["tasks"]) >= 1
        task_id = plan["tasks"][0]["id"]

        upd = client.patch(
            f"/api/v1/personalization/plan/tasks/{task_id}",
            json={"candidate_session_id": owner, "completion_status": "Completed"},
        )
        assert upd.status_code == 200
        assert upd.json()["completion_status"] == "Completed"

        # Ownership isolation (403)
        intruder_upd = client.patch(
            f"/api/v1/personalization/plan/tasks/{task_id}",
            json={"candidate_session_id": "intruder", "completion_status": "Pending"},
        )
        assert intruder_upd.status_code == 403

        # 6. Question personalization context & prompt integration
        q_ctx = get_question_personalization_context(db, owner, "GenAI Engineer Intern")
        assert q_ctx is not None
        assert "SQL" in q_ctx["weak_topics"]
        assert "Caching" in q_ctx["topics_requiring_reassessment"]
        assert len(q_ctx["avoid_repeating_questions"]) == 4

        _, user_prompt = build_question_generation_prompts(
            category="Technical",
            difficulty="Medium",
            target_role="GenAI Engineer Intern",
            question_count=3,
            duration_minutes=15,
            candidate_context={"skills": ["Python", "SQL"]},
            jd_context=None,
            distribution_plan={"Technical": 3},
            personalization_context=q_ctx,
        )
        assert "personalization_context" in user_prompt
        assert "avoid_repeating_questions" in user_prompt
    finally:
        db.close()
        _cleanup(owner, resume_id)


def test_phase17_personalization_ui_via_apptest(client: TestClient, monkeypatch) -> None:
    """Verify Phase 17 Personalization & Continuous Learning UI section in analytics_panel.py via AppTest."""
    import inspect
    import textwrap
    import httpx
    from streamlit.testing.v1 import AppTest

    owner = f"p17-ui-{uuid.uuid4().hex[:6]}"
    resume_id, session_ids = _seed_candidate_history(owner)
    db = get_session_factory()()
    try:
        s2 = db.get(InterviewSessionRecord, session_ids[1])
        assert s2 is not None
        on_interview_completed(db, get_settings(), s2)

        def _fake_httpx_get(url: str, params=None, timeout=15.0):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            return client.get(path, params=params)

        def _fake_httpx_post(url: str, json=None, params=None, timeout=15.0):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            return client.post(path, json=json, params=params)

        monkeypatch.setattr(httpx, "get", _fake_httpx_get)
        monkeypatch.setattr(httpx, "post", _fake_httpx_post)

        def _app_script():
            import streamlit as st
            from frontend.components.analytics_panel import render_analytics_panel
            st.session_state["mocksarthi_session_id"] = "__OWNER__"
            render_analytics_panel("http://testserver")

        script_code = textwrap.dedent(
            textwrap.dedent(inspect.getsource(_app_script))
            .replace("def _app_script():\n", "")
            .replace("__OWNER__", owner)
        )
        at = AppTest.from_string(script_code)
        at.run(timeout=20)
        assert not at.exception
        subheaders = [s.value for s in at.subheader]
        assert "Personalization & Continuous Learning (Phase 17)" in subheaders

        gen_btns = [b for b in at.button if "Generate / Update Daily Plan" in b.label]
        assert gen_btns
        gen_btns[0].click().run(timeout=20)
        assert not at.exception
        captions = "\n".join(c.value for c in at.caption)
        assert "Planned:" in captions
    finally:
        db.close()
        _cleanup(owner, resume_id)
