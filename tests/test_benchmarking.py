"""Focused tests for Phase 15: Real-World Interview Simulation & Benchmarking."""

import uuid

from fastapi.testclient import TestClient

from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.resume import CandidateProfile, EducationItem, SkillsProfile


def _seed_simulation_sessions(owner: str) -> tuple[str, dict[str, str]]:
    init_db()
    resume_id = str(uuid.uuid4())
    jd_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    session_ids: dict[str, str] = {}

    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id=owner,
                original_filename="phase15.pdf",
                file_path="storage/resumes/phase15.pdf",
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
                job_title="Backend Developer",
                raw_jd_text="Need Python, FastAPI, PostgreSQL, and Redis.",
                jd_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                extracted_jd_profile={"required_skills": {"frameworks": ["FastAPI"], "databases": ["PostgreSQL", "Redis"]}},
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
                target_role="Backend Developer",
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
            ("Technical", "FastAPI"),
            ("Coding", "DSA"),
            ("Project-Based", "MockAPI"),
            ("Behavioral", "Teamwork"),
        ]
        q_ids: list[str] = []
        for idx, (cat, sub) in enumerate(q_defs, start=1):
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
                    difficulty="Medium",
                    question_type="coding" if cat == "Coding" else "conceptual",
                    related_skill=sub,
                    related_concept=sub,
                    source_context="resume",
                    estimated_time_minutes=5,
                    interviewer_guidance={"interview_objective": "Test depth"},
                )
            )
        db.flush()

        configs = [
            ("prev_mixed", "Mixed", "Backend Developer", 62.0, True),
            ("latest_mixed", "Mixed", "Backend Developer", 82.0, False),
            ("insufficient", "Technical", "Python Developer", 75.0, False),
        ]
        for key, cat, role, base_score, include_failed in configs:
            sid = str(uuid.uuid4())
            session_ids[key] = sid
            db.add(
                InterviewSessionRecord(
                    id=sid,
                    candidate_session_id=owner,
                    question_set_id=qset_id,
                    resume_id=resume_id,
                    jd_analysis_id=jd_id if role == "Backend Developer" else None,
                    target_role=role,
                    category=cat,
                    difficulty="Medium",
                    communication_mode="text",
                    status="COMPLETED",
                    current_question_position=4,
                    total_questions=4,
                    duration_minutes=20,
                )
            )
            db.flush()

            limit_q = 1 if key == "insufficient" else 4
            for idx in range(limit_q):
                qid = q_ids[idx]
                aid = str(uuid.uuid4())
                db.add(
                    InterviewAnswerRecord(
                        id=aid,
                        session_id=sid,
                        question_id=qid,
                        answer_content=f"Answer {idx + 1}",
                        submission_status="submitted",
                    )
                )
                db.flush()
                is_failed = include_failed and idx == 3
                db.add(
                    AnswerEvaluationRecord(
                        id=str(uuid.uuid4()),
                        answer_id=aid,
                        question_id=qid,
                        session_id=sid,
                        overall_score=None if is_failed else base_score,
                        dimension_scores={
                            "technical_accuracy": base_score,
                            "conceptual_understanding": base_score,
                            "problem_solving_and_reasoning": base_score - 2,
                            "completeness": base_score - 4,
                            "communication_clarity": base_score + 2,
                        },
                        feedback={"missing_concepts": ["Redis caching"] if base_score < 70 else []},
                        evaluation_confidence="high",
                        evaluation_status="failed" if is_failed else "completed",
                    )
                )
        db.commit()
    finally:
        db.close()
    return resume_id, session_ids


def _cleanup(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def test_benchmark_profiles_structure_jd_insufficient_and_comparison(client: TestClient) -> None:
    """Verify Phase 15 role profiles, simulation structure, JD benchmarking, failed exclusion, comparison & isolation."""
    # 1. Profiles & Structure Plan
    profs = client.get("/api/v1/benchmarks/profiles")
    assert profs.status_code == 200
    names = {p["profile_name"] for p in profs.json()}
    assert {"Python Developer", "Backend Developer", "GenAI Engineer", "AI/ML Intern", "Data Analyst", "Software Developer"}.issubset(names)

    for sim_type in [
        "Technical Interview",
        "Coding and Problem-Solving Interview",
        "Project Deep-Dive Interview",
        "HR and Behavioral Interview",
        "Mixed Technical + HR Interview",
    ]:
        sp = client.get(
            "/api/v1/benchmarks/structure-plan",
            params={"simulation_type": sim_type, "target_level": "Internship", "duration_minutes": 20},
        )
        assert sp.status_code == 200
        assert len(sp.json()["sections"]) >= 4

    owner = f"phase15-{uuid.uuid4().hex[:6]}"
    resume_id, sids = _seed_simulation_sessions(owner)
    try:
        # 2. Failed evaluation excluded; JD used; Approaching/Below Expected band
        prev_bm = client.get(
            f"/api/v1/benchmarks/sessions/{sids['prev_mixed']}",
            params={"target_level": "Internship", "candidate_session_id": owner},
        )
        assert prev_bm.status_code == 200, prev_bm.text
        p_data = prev_bm.json()
        assert p_data["benchmark_profile"] == "Backend Developer"
        assert p_data["jd_used"] is True
        assert p_data["evaluated_answers"] == 3  # 1 failed excluded
        assert p_data["benchmark_band"] in {"Below Expected", "Approaching Expected"}

        # 3. Latest improved session -> Above Expected
        lat_bm = client.get(
            f"/api/v1/benchmarks/sessions/{sids['latest_mixed']}",
            params={"target_level": "Internship", "candidate_session_id": owner},
        )
        assert lat_bm.status_code == 200
        assert lat_bm.json()["benchmark_band"] == "Above Expected"

        # 4. Insufficient evidence session -> Insufficient Evidence
        ins_bm = client.get(
            f"/api/v1/benchmarks/sessions/{sids['insufficient']}",
            params={"target_level": "Internship", "candidate_session_id": owner},
        )
        assert ins_bm.status_code == 200
        assert ins_bm.json()["benchmark_band"] == "Insufficient Evidence"
        assert ins_bm.json()["overall_score"] is None

        # 5. Fair historical comparison
        cmp_ok = client.get(
            "/api/v1/benchmarks/compare",
            params={
                "previous_session_id": sids["prev_mixed"],
                "latest_session_id": sids["latest_mixed"],
                "candidate_session_id": owner,
            },
        )
        assert cmp_ok.status_code == 200
        assert cmp_ok.json()["comparable"] is True
        assert cmp_ok.json()["score_difference"] > 0

        # 6. Ownership isolation (403)
        assert (
            client.get(
                f"/api/v1/benchmarks/sessions/{sids['latest_mixed']}",
                params={"candidate_session_id": "intruder"},
            ).status_code
            == 403
        )
    finally:
        _cleanup(resume_id)


def test_phase15_interview_panel_ui_via_apptest(client: TestClient, monkeypatch) -> None:
    """Verify Phase 15 Streamlit UI additions in interview_panel.py via AppTest."""
    import inspect
    import textwrap
    import httpx
    from streamlit.testing.v1 import AppTest

    owner = f"phase15-ui-{uuid.uuid4().hex[:6]}"
    resume_id, sids = _seed_simulation_sessions(owner)
    try:
        def _fake_httpx_get(url: str, params=None, timeout=15.0):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            return client.get(path, params=params)

        def _fake_httpx_post(url: str, json=None, params=None, timeout=15.0):
            path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
            return client.post(path, json=json, params=params)

        monkeypatch.setattr(httpx, "get", _fake_httpx_get)
        monkeypatch.setattr(httpx, "post", _fake_httpx_post)

        # 1. Setup view (no active session) -> Target Level & Simulation Type selectors
        def _setup_script():
            import streamlit as st
            from frontend.components.interview_panel import render_interview_panel
            st.session_state["mocksarthi_session_id"] = "__OWNER__"
            render_interview_panel("http://testserver")

        setup_code = textwrap.dedent(
            textwrap.dedent(inspect.getsource(_setup_script))
            .replace("def _setup_script():\n", "")
            .replace("__OWNER__", owner)
        )
        at_setup = AppTest.from_string(setup_code)
        at_setup.run(timeout=20)
        assert not at_setup.exception
        sb_labels = [sb.label for sb in at_setup.selectbox]
        assert "Target Level" in sb_labels
        assert "Simulation Type" in sb_labels

        # 2. Completed session view -> Phase 15 Benchmark Results & Historical Comparison
        def _completed_script():
            import streamlit as st
            from frontend.components.interview_panel import render_interview_panel
            st.session_state["mocksarthi_session_id"] = "__OWNER__"
            st.session_state["active_interview_id"] = "__SID__"
            render_interview_panel("http://testserver")

        comp_code = textwrap.dedent(
            textwrap.dedent(inspect.getsource(_completed_script))
            .replace("def _completed_script():\n", "")
            .replace("__OWNER__", owner)
            .replace("__SID__", sids["latest_mixed"])
        )
        at_comp = AppTest.from_string(comp_code)
        at_comp.run(timeout=20)
        assert not at_comp.exception
        markdown_text = "\n".join(m.value for m in at_comp.markdown)
        assert "Internal Practice Benchmark Results (Phase 15)" in markdown_text
        assert any(m.value == "Above Expected" for m in at_comp.metric)
        assert any("Compare Against Previous Simulation" in sb.label for sb in at_comp.selectbox)
        cmp_btns = [b for b in at_comp.button if "Compare Benchmark History" in b.label]
        assert cmp_btns
        cmp_btns[0].click().run(timeout=20)
        assert not at_comp.exception
        assert any("Delta:" in m.value for m in at_comp.markdown)
    finally:
        _cleanup(resume_id)
