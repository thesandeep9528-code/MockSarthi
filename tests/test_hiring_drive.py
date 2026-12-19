"""Tests for Multi-Round Company Hiring Simulation & backward compatibility."""

import uuid
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.hiring_drive import HiringDriveRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.question import (
    AdaptiveMetadata,
    CodingExampleCase,
    CodingProblemSpec,
    InterviewerGuidance,
    QuestionDetailView,
    QuestionSetResponse,
)


def _seed_resume(owner: str) -> str:
    init_db()
    db = get_session_factory()()
    rid = str(uuid.uuid4())
    try:
        db.add(
            ResumeRecord(
                id=rid,
                session_id=owner,
                original_filename="hiring_drive_test.pdf",
                file_path=f"storage/resumes/{rid}.pdf",
                file_size_bytes=1024,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="Python FastAPI PostgreSQL RAG project",
                structured_profile={
                    "skills": {"programming_languages": ["Python", "SQL"]},
                    "projects": [{"project_name": "MockSarthi"}],
                    "experience": [],
                },
                processing_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.commit()
    finally:
        db.close()
    return rid


def _cleanup(owner: str, resume_id: str) -> None:
    from sqlalchemy import delete

    db = get_session_factory()()
    try:
        db.execute(delete(HiringDriveRecord).where(HiringDriveRecord.candidate_session_id == owner))
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def test_multi_round_lifecycle_transitions_modes_report_and_isolation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify 5-round creation, lock enforcement, shared engine start, round transitions, report, and 403 isolation."""
    owner = f"hd-owner-{uuid.uuid4().hex[:6]}"
    resume_id = _seed_resume(owner)

    def _fake_generate_qset(db, settings, request, include_guidance=False, openai_client=None):
        qset_id = str(uuid.uuid4())
        qset = QuestionSetRecord(
            id=qset_id,
            resume_id=request.resume_id,
            jd_analysis_id=request.jd_analysis_id,
            target_role=request.target_role,
            category=request.category,
            difficulty="Medium",
            requested_question_count=1,
            duration_minutes=request.duration_minutes,
            generation_status="completed",
        )
        db.add(qset)
        db.flush()
        qid = str(uuid.uuid4())
        q = GeneratedQuestionRecord(
            id=qid,
            question_set_id=qset_id,
            order_index=1,
            question_text=f"Sample {request.category} question for {request.target_role}",
            category=request.category,
            subcategory=request.category,
            difficulty="Medium",
            question_type="coding" if request.category == "Coding" else "conceptual",
            source_context="resume",
            estimated_time_minutes=5,
            interviewer_guidance={"interview_objective": "Test depth"},
        )
        db.add(q)
        db.commit()
        db.refresh(qset)
        return QuestionSetResponse(
            id=qset_id,
            resume_id=request.resume_id,
            target_role=request.target_role,
            category=request.category,
            difficulty="Medium",
            requested_question_count=1,
            generated_question_count=1,
            duration_minutes=request.duration_minutes,
            generation_status="completed",
            created_at=qset.created_at,
            questions=[
                QuestionDetailView(
                    id=qid,
                    order_index=1,
                    question_text=q.question_text,
                    category=request.category,
                    subcategory=request.category,
                    difficulty="Medium",
                    question_type=q.question_type,
                    source_context="resume",
                    estimated_time_minutes=5,
                    coding_spec=(
                        CodingProblemSpec(
                            problem_statement="Two Sum",
                            input_output_spec="list, int -> list",
                            constraints=["n <= 10^4"],
                            example_test_cases=[CodingExampleCase(input="[2,7], 9", output="[0,1]")],
                            edge_cases=["empty"],
                            expected_concepts=["hash map"],
                        )
                        if request.category == "Coding"
                        else None
                    ),
                    interviewer_guidance=InterviewerGuidance(
                        interview_objective="Test",
                        cognitive_level="Applying",
                        adaptive_metadata=AdaptiveMetadata(difficulty_tier_numeric=2),
                    ),
                )
            ],
        )

    monkeypatch.setattr("backend.app.services.hiring_drive_service.generate_question_set", _fake_generate_qset)
    monkeypatch.setattr(
        "backend.app.services.interview.controller.generate_interviewer_turn",
        lambda **kwargs: (SimpleNamespace(acknowledgement="Got it.", interviewer_message="Welcome to the round."), 0, 10),
    )

    try:
        # 1. Create 5-round hiring drive
        create_resp = client.post(
            "/api/v1/hiring-drives",
            json={
                "resume_id": resume_id,
                "company_name": "Acme GenAI",
                "target_role": "GenAI Intern",
                "communication_mode": "text",
                "difficulty": "Adaptive",
                "feedback_mode": "simulation",
                "questions_per_round": 1,
                "candidate_session_id": owner,
            },
        )
        assert create_resp.status_code == 201, create_resp.text
        drive = create_resp.json()
        drive_id = drive["id"]
        assert len(drive["rounds"]) == 5
        assert [r["round_name"] for r in drive["rounds"]] == [
            "Online Assessment",
            "Technical Interview 1",
            "Generative AI Technical Interview",
            "Project Deep Dive",
            "HR and Managerial Interview",
        ]
        assert drive["rounds"][0]["status"] == "READY"
        assert drive["rounds"][1]["status"] == "LOCKED"

        # 2. Cannot start locked Round 2 before Round 1
        locked_resp = client.post(
            f"/api/v1/hiring-drives/{drive_id}/rounds/2/start",
            params={"candidate_session_id": owner},
        )
        assert locked_resp.status_code == 409

        # 3. Ownership isolation (403)
        assert (
            client.get(
                f"/api/v1/hiring-drives/{drive_id}",
                params={"candidate_session_id": "intruder"},
            ).status_code
            == 403
        )

        # 4. Run through all 5 rounds (testing text, voice, and video mode preservation)
        modes = ["text", "voice", "video", "text", "voice"]
        for r_num in range(1, 6):
            start_resp = client.post(
                f"/api/v1/hiring-drives/{drive_id}/rounds/{r_num}/start",
                params={"candidate_session_id": owner, "communication_mode": modes[r_num - 1]},
            )
            assert start_resp.status_code == 200, start_resp.text
            s_data = start_resp.json()
            sess_id = s_data["session"]["id"]
            assert s_data["session"]["communication_mode"] == modes[r_num - 1]
            assert s_data["initial_turn"]["active_question"] is not None

            # Mark session COMPLETED + seed a Phase 6 evaluation for deterministic round scoring
            db = get_session_factory()()
            try:
                sess_rec = db.get(InterviewSessionRecord, sess_id)
                assert sess_rec is not None
                sess_rec.status = "COMPLETED"
                q_id = s_data["initial_turn"]["active_question"]["id"]
                ans_id = str(uuid.uuid4())
                db.add(
                    InterviewAnswerRecord(
                        id=ans_id,
                        session_id=sess_id,
                        question_id=q_id,
                        answer_content="Detailed candidate answer.",
                        submission_status="submitted",
                    )
                )
                db.flush()
                db.add(
                    AnswerEvaluationRecord(
                        id=str(uuid.uuid4()),
                        answer_id=ans_id,
                        question_id=q_id,
                        session_id=sess_id,
                        overall_score=80.0 + r_num,
                        dimension_scores={"technical_accuracy": 80.0 + r_num},
                        feedback={"strengths": ["Clear"]},
                        evaluation_confidence="high",
                        evaluation_status="completed",
                    )
                )
                db.commit()
            finally:
                db.close()

            adv_resp = client.post(
                f"/api/v1/hiring-drives/{drive_id}/rounds/{r_num}/advance",
                params={"candidate_session_id": owner},
            )
            assert adv_resp.status_code == 200, adv_resp.text
            adv = adv_resp.json()
            assert adv["completed_round"]["status"] == "COMPLETED"
            assert adv["completed_round"]["round_score"] == 80.0 + r_num
            if r_num < 5:
                assert adv["next_round"]["round_number"] == r_num + 1
                assert adv["next_round"]["status"] == "READY"
            else:
                assert adv["drive"]["status"] == "COMPLETED"
                assert adv["drive"]["hiring_decision"] == "Strong Hire"

        # 5. Final multi-round report
        rep = client.get(
            f"/api/v1/hiring-drives/{drive_id}/report",
            params={"candidate_session_id": owner},
        )
        assert rep.status_code == 200
        assert rep.json()["completed_rounds"] == 5
        assert rep.json()["overall_score"] == 83.0
    finally:
        _cleanup(owner, resume_id)


def test_hiring_drive_panel_renders_via_apptest(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify hiring_drive_panel.py renders cleanly in Streamlit AppTest without breaking UI."""
    import inspect
    import textwrap
    import httpx
    from streamlit.testing.v1 import AppTest

    owner = f"hd-ui-{uuid.uuid4().hex[:6]}"
    resume_id = _seed_resume(owner)

    def _fake_get(url: str, params=None, timeout=15.0):
        path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
        return client.get(path, params=params)

    def _fake_post(url: str, json=None, params=None, timeout=90.0):
        path = "/" + url.split("://", 1)[-1].split("/", 1)[-1]
        return client.post(path, json=json, params=params)

    monkeypatch.setattr(httpx, "get", _fake_get)
    monkeypatch.setattr(httpx, "post", _fake_post)

    try:
        def _app_script():
            import streamlit as st
            from frontend.components.hiring_drive_panel import render_hiring_drive_panel
            st.session_state["mocksarthi_session_id"] = "__OWNER__"
            render_hiring_drive_panel("http://testserver")

        code = textwrap.dedent(
            textwrap.dedent(inspect.getsource(_app_script))
            .replace("def _app_script():\n", "")
            .replace("__OWNER__", owner)
        )
        at = AppTest.from_string(code)
        at.run(timeout=20)
        assert not at.exception
        assert any("Multi-Round Company Hiring Simulation" in s.value for s in at.subheader)
        create_btns = [b for b in at.button if "Create 5-Round Hiring Simulation" in b.label]
        assert create_btns
        create_btns[0].click().run(timeout=20)
        assert not at.exception
        assert any("Round 1: Online Assessment" in m.value for m in at.markdown)
    finally:
        _cleanup(owner, resume_id)
