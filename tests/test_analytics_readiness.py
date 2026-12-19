"""Tests for Phase 14: Advanced Performance Analytics & Interview Readiness Engine."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient

from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.models.voice import VoiceTurnRecord
from backend.app.schemas.resume import CandidateProfile, EducationItem, SkillsProfile


def _seed_analytics_history(owner: str, include_voice: bool = False) -> str:
    init_db()
    resume_id = str(uuid.uuid4())
    jd_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)

    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id=owner,
                original_filename="phase14.pdf",
                file_path="storage/resumes/phase14.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI SQL PostgreSQL.",
                structured_profile=CandidateProfile(
                    education=[EducationItem(degree="B.Tech", institution="NIT", graduation_year="2025")],
                    skills=SkillsProfile(programming_languages=["Python", "SQL"]),
                ).model_dump(),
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
                company_name="Acme",
                job_title="Python Backend Intern",
                raw_jd_text="Need Python, FastAPI, Redis, and SQL optimization skills.",
                jd_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                missing_or_weak_requirements=[{"requirement": "Redis", "status": "missing"}],
                processing_status="completed",
            )
        )
        db.flush()
        db.add(
            QuestionSetRecord(
                id=qset_id,
                resume_id=resume_id,
                jd_analysis_id=jd_id,
                session_id=owner,
                target_role="Python Backend Intern",
                category="Mixed",
                difficulty="Medium",
                requested_question_count=4,
                duration_minutes=20,
                generation_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()

        q_defs = [
            ("Technical", "Python", "Easy"),
            ("Technical", "SQL", "Medium"),
            ("Coding", "DSA", "Medium"),
            ("Project-Based", "MockAPI", "Hard"),
        ]
        q_ids: list[str] = []
        for idx, (cat, sub, diff) in enumerate(q_defs, start=1):
            qid = str(uuid.uuid4())
            q_ids.append(qid)
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=f"Q{idx} ({cat}/{sub})",
                    category=cat,
                    subcategory=sub,
                    difficulty=diff,
                    question_type="coding" if cat == "Coding" else "conceptual",
                    related_skill=sub,
                    related_concept=sub,
                    source_context="resume",
                    estimated_time_minutes=5,
                    interviewer_guidance={"interview_objective": "Test depth"},
                )
            )
        db.flush()

        # Session 1 (older, lower scores) & Session 2 (newer, improved scores)
        for s_idx, (base_score, comm_mode, days_ago) in enumerate(
            [(62.0, "text", 2), (84.0, "voice" if include_voice else "text", 0)],
            start=1,
        ):
            sid = str(uuid.uuid4())
            db.add(
                InterviewSessionRecord(
                    id=sid,
                    candidate_session_id=owner,
                    question_set_id=qset_id,
                    resume_id=resume_id,
                    jd_analysis_id=jd_id,
                    target_role="Python Backend Intern",
                    category="Mixed" if s_idx == 1 else "Technical",
                    difficulty="Easy" if s_idx == 1 else "Medium",
                    communication_mode=comm_mode,
                    status="COMPLETED",
                    current_question_position=4,
                    total_questions=4,
                    duration_minutes=20,
                    created_at=now - timedelta(days=days_ago),
                )
            )
            db.flush()

            for q_idx, qid in enumerate(q_ids):
                aid = str(uuid.uuid4())
                db.add(
                    InterviewAnswerRecord(
                        id=aid,
                        session_id=sid,
                        question_id=qid,
                        answer_content=f"Answer {q_idx + 1}",
                        submission_status="submitted",
                    )
                )
                db.flush()

                # Make Q4 in Session 2 a failed eval & Q3 in Session 1 low-confidence to test exclusions
                ev_status = "failed" if (s_idx == 2 and q_idx == 3) else "completed"
                ev_conf = "low" if (s_idx == 1 and q_idx == 2) else "high"
                fb = {
                    "summary": "Feedback summary",
                    "incorrect_statements": ["Missed SQL index selectivity"] if q_idx == 1 else [],
                    "missing_concepts": ["Missing transaction isolation details"] if q_idx in {0, 1} else [],
                }
                if q_idx == 2:
                    fb["coding_details"] = {
                        "logic_correctness": "Correct",
                        "edge_case_handling": "Missed empty input edge case",
                        "time_complexity": "O(n)",
                        "space_complexity": "O(1)",
                        "optimization_opportunities": ["Use hash map"],
                    }

                db.add(
                    AnswerEvaluationRecord(
                        id=str(uuid.uuid4()),
                        answer_id=aid,
                        question_id=qid,
                        session_id=sid,
                        overall_score=None if ev_status == "failed" else base_score + q_idx,
                        dimension_scores={
                            "technical_accuracy": base_score,
                            "conceptual_understanding": base_score + 2,
                            "problem_solving_and_reasoning": base_score - 1,
                            "completeness": base_score - 3,
                            "communication_clarity": base_score + 4,
                        },
                        feedback=fb,
                        evaluation_confidence=ev_conf,
                        evaluation_status=ev_status,
                        created_at=now - timedelta(days=days_ago, minutes=10 - q_idx),
                    )
                )

            if include_voice and comm_mode == "voice":
                for vt_i in range(2):
                    db.add(
                        VoiceTurnRecord(
                            id=str(uuid.uuid4()),
                            session_id=sid,
                            question_id=q_ids[vt_i],
                            turn_state="IDLE",
                            communication_mode="voice",
                            transcription_status="completed",
                            tts_status="completed",
                            delivery_metrics={
                                "word_count": 45,
                                "duration_seconds": 20.0,
                                "speaking_pace_wpm": 135.0,
                                "filler_word_count": 1,
                                "filler_word_rate_per_min": 3.0,
                                "long_pause_count": 0,
                            },
                        )
                    )
        db.commit()
    finally:
        db.close()
    return resume_id


def _cleanup(resume_id: str, owner: str) -> None:
    from backend.app.models.analytics import AnalyticsSnapshotRecord, PreparationRoadmapItemRecord
    from sqlalchemy import delete

    db = get_session_factory()()
    try:
        db.execute(delete(AnalyticsSnapshotRecord).where(AnalyticsSnapshotRecord.candidate_session_id == owner))
        db.execute(delete(PreparationRoadmapItemRecord).where(PreparationRoadmapItemRecord.candidate_session_id == owner))
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def test_analytics_exclusions_trends_mistakes_readiness_and_roadmap(client: TestClient) -> None:
    """Verify multi-session analytics, failed/low-confidence exclusion, coding, voice isolation, readiness & roadmap."""
    owner = f"phase14-user-{uuid.uuid4().hex[:6]}"
    resume_id = _seed_analytics_history(owner, include_voice=False)
    try:
        ov = client.get("/api/v1/analytics/overview", params={"candidate_session_id": owner})
        assert ov.status_code == 200, ov.text
        data = ov.json()

        assert data["completed_interviews"] == 2
        # 8 answers total: 1 failed + 1 low-confidence excluded -> 6 reliable
        assert data["evaluated_answers"] == 6
        assert data["excluded_failed_evaluations"] == 1
        assert data["excluded_low_confidence_evaluations"] == 1
        assert data["overall_trend"] == "improving"
        assert data["improvement_delta"] > 0
        # Text-only sessions must NEVER fabricate voice delivery scores
        assert data["voice_delivery"]["available"] is False
        assert data["coding_performance"]["available"] is True

        # Categories
        cats = client.get("/api/v1/analytics/categories", params={"candidate_session_id": owner}).json()
        assert any(c["category"] == "Technical" for c in cats)

        # Recurring mistake detection (>= 2 occurrences)
        mistakes = client.get("/api/v1/analytics/mistakes", params={"candidate_session_id": owner}).json()
        assert len(mistakes) >= 1
        assert all(m["occurrences"] >= 2 for m in mistakes)
        assert all(len(m["supporting_evaluation_ids"]) >= 2 for m in mistakes)

        # Fair comparison warns when category & difficulty differ
        trends = client.get("/api/v1/analytics/trends", params={"candidate_session_id": owner}).json()
        assert len(trends) == 2
        cmp_res = client.get(
            "/api/v1/analytics/compare",
            params={
                "candidate_session_id": owner,
                "session_a_id": trends[0]["session_id"],
                "session_b_id": trends[1]["session_id"],
            },
        ).json()
        assert cmp_res["comparable"] is False
        assert len(cmp_res["comparability_warnings"]) >= 2

        # Readiness & JD-prioritized Roadmap persistence
        roadmap = client.get(
            "/api/v1/analytics/roadmap",
            params={"candidate_session_id": owner, "target_role": "Python Backend Intern"},
        ).json()
        assert any("Redis" in r["skill_or_topic"] for r in roadmap)
        item_id = roadmap[0]["id"]

        upd = client.patch(
            f"/api/v1/analytics/roadmap/{item_id}",
            json={"completion_status": "In Progress", "candidate_session_id": owner},
        )
        assert upd.status_code == 200
        assert upd.json()["completion_status"] == "In Progress"

        # Ownership isolation (403)
        assert (
            client.patch(
                f"/api/v1/analytics/roadmap/{item_id}",
                json={"completion_status": "Completed", "candidate_session_id": "intruder"},
            ).status_code
            == 403
        )

        # Refresh persists snapshot
        ref = client.post("/api/v1/analytics/refresh", params={"candidate_session_id": owner})
        assert ref.status_code == 200
    finally:
        _cleanup(resume_id, owner)


def test_insufficient_evidence_and_voice_delivery_metrics(client: TestClient) -> None:
    """Verify single-session insufficient evidence gating and voice-only delivery metrics."""
    # Empty user -> Insufficient Evidence
    empty_ov = client.get("/api/v1/analytics/overview", params={"candidate_session_id": "no-sessions-user"}).json()
    assert empty_ov["readiness"]["overall_label"] == "Insufficient Evidence"
    assert empty_ov["readiness"]["overall_score"] is None

    # User with voice turns -> Voice delivery & Communication readiness available
    owner = f"phase14-voice-{uuid.uuid4().hex[:6]}"
    resume_id = _seed_analytics_history(owner, include_voice=True)
    try:
        ov = client.get("/api/v1/analytics/overview", params={"candidate_session_id": owner}).json()
        assert ov["voice_delivery"]["available"] is True
        assert ov["voice_delivery"]["average_speaking_pace_wpm"] == 135.0
        comm_ind = [i for i in ov["readiness"]["indicators"] if i["domain"] == "Communication (Voice)"][0]
        assert comm_ind["sufficient_evidence"] is True
        assert comm_ind["score"] is not None
    finally:
        _cleanup(resume_id, owner)


def test_analytics_dashboard_renders_all_tabs_via_apptest(client: TestClient, monkeypatch) -> None:
    """Exercise Streamlit analytics_panel.py in AppTest backed by real Phase 14 API responses."""
    from streamlit.testing.v1 import AppTest
    import httpx

    owner = f"phase14-ui-{uuid.uuid4().hex[:6]}"
    resume_id = _seed_analytics_history(owner, include_voice=True)
    try:
        def _fake_httpx_get(url: str, params=None, timeout=15.0):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            return client.get(path, params=params)

        monkeypatch.setattr(httpx, "get", _fake_httpx_get)

        def _app_script():
            import streamlit as st
            from frontend.components.analytics_panel import render_analytics_panel
            st.session_state["mocksarthi_session_id"] = "__OWNER__"
            render_analytics_panel("http://testserver")

        import inspect
        src = inspect.getsource(_app_script)
        # Dedent and call directly
        import textwrap
        script_body = textwrap.dedent(src).replace(
            "def _app_script():\n", ""
        ).replace("__OWNER__", owner)
        # Strip one indentation level from body
        script_code = textwrap.dedent(script_body)

        at = AppTest.from_string(script_code)
        at.run(timeout=15)
        assert not at.exception
        assert len(at.tabs) == 5
        assert len(at.metric) >= 4
        assert any("Interview Ready" in m.value or "Developing" in m.value or "Needs Improvement" in m.value for m in at.metric)
    finally:
        _cleanup(resume_id, owner)
