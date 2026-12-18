"""Tests for Phase 5: Shared AI Interview Engine."""

import uuid

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.exceptions import InterviewStateError, LLMServiceError
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.interview import SubmitAnswerRequest
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.interview.controller import start_interview, submit_candidate_answer


def _seed_resume_for_phase5() -> str:
    init_db()
    resume_id = str(uuid.uuid4())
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
    session = get_session_factory()()
    try:
        session.add(
            ResumeRecord(
                id=resume_id,
                session_id="phase5-test",
                original_filename="phase5.pdf",
                file_path="storage/resumes/phase5.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI PostgreSQL MockAPI.",
                structured_profile=profile.model_dump(),
                processing_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        session.commit()
    finally:
        session.close()
    return resume_id


def _cleanup_phase5(resume_id: str) -> None:
    session = get_session_factory()()
    try:
        res = session.get(ResumeRecord, resume_id)
        if res:
            session.delete(res)
        session.commit()
    finally:
        session.close()


def _failing_openai_client(exc: Exception):
    class _FailingCompletions:
        def parse(self, **kwargs):
            raise exc

    return type("FakeOpenAI", (), {"chat": type("Chat", (), {"completions": _FailingCompletions()})()})()


def test_live_interview_lifecycle_isolation_and_failure_safety(client: TestClient) -> None:
    """End-to-end Phase 5 test using a real Phase 4 generated question set and live OpenAI."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 5 integration test.")

    resume_id = _seed_resume_for_phase5()
    try:
        # Generate a real 2-question Phase 4 set
        q_resp = client.post(
            "/api/v1/questions/generate",
            json={
                "resume_id": resume_id,
                "target_role": "Python Backend Intern",
                "category": "Technical",
                "difficulty": "Easy",
                "question_count": 2,
                "duration_minutes": 15,
                "session_id": "phase5-test",
            },
        )
        assert q_resp.status_code == 201, q_resp.text
        qset = q_resp.json()
        assert qset["generated_question_count"] >= 2

        # 1. Create Session A (text) and Session B (voice metadata) for isolation check
        s_a = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset["id"],
                "communication_mode": "text",
                "enable_followups": False,
            },
        )
        assert s_a.status_code == 201, s_a.text
        sess_a = s_a.json()
        assert sess_a["status"] == "CREATED"
        assert sess_a["current_question_position"] == 0

        s_b = client.post(
            "/api/v1/interviews/sessions",
            json={"question_set_id": qset["id"], "communication_mode": "voice"},
        )
        assert s_b.status_code == 201
        sess_b = s_b.json()

        # Cannot get current question or submit answer before starting
        assert client.get(f"/api/v1/interviews/sessions/{sess_a['id']}/current-question").status_code == 409

        # 2. Simulate OpenAI failure on start_interview -> must NOT corrupt CREATED state
        db = get_session_factory()()
        try:
            req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            rate_err = openai.RateLimitError("rate limit", response=httpx.Response(429, request=req), body=None)
            with pytest.raises(LLMServiceError):
                start_interview(db, sess_a["id"], settings, openai_client=_failing_openai_client(rate_err))
            db.expire_all()
            reloaded = db.get(InterviewSessionRecord, sess_a["id"])
            assert reloaded is not None
            assert reloaded.status == "CREATED"
            assert reloaded.current_question_position == 0
        finally:
            db.close()

        # 3. Start Session A -> IN_PROGRESS + Q1
        start_resp = client.post(f"/api/v1/interviews/sessions/{sess_a['id']}/start")
        assert start_resp.status_code == 200, start_resp.text
        turn1 = start_resp.json()
        assert turn1["session"]["status"] == "IN_PROGRESS"
        assert turn1["session"]["current_question_position"] == 1
        q1 = turn1["active_question"]
        assert q1["order_index"] == 1
        print(
            f"\n[Phase 5 Start] tokens={turn1['llm_tokens_used']} latency_ms={turn1['llm_latency_ms']} "
            f"utterance={turn1['interviewer_utterance']['text'][:120]}..."
        )

        # Verify current-question endpoint matches Q1
        cur_q1 = client.get(f"/api/v1/interviews/sessions/{sess_a['id']}/current-question")
        assert cur_q1.status_code == 200
        assert cur_q1.json()["id"] == q1["id"]

        # Cannot submit answer for Q2 (not issued yet)
        q2_id = qset["questions"][1]["id"]
        wrong_q_resp = client.post(
            f"/api/v1/interviews/sessions/{sess_a['id']}/answer",
            json={"question_id": q2_id, "answer_text": "Premature answer"},
        )
        assert wrong_q_resp.status_code == 400

        # 4. Pause and verify answering while PAUSED is blocked, then Resume
        assert client.post(f"/api/v1/interviews/sessions/{sess_a['id']}/pause").json()["status"] == "PAUSED"
        paused_ans = client.post(
            f"/api/v1/interviews/sessions/{sess_a['id']}/answer",
            json={"question_id": q1["id"], "answer_text": "Answer while paused"},
        )
        assert paused_ans.status_code == 409
        assert client.post(f"/api/v1/interviews/sessions/{sess_a['id']}/resume").json()["status"] == "IN_PROGRESS"

        # 5. Simulate OpenAI failure on submit_answer -> must NOT save answer or advance position
        db = get_session_factory()()
        try:
            conn_err = openai.APIConnectionError(request=httpx.Request("POST", "https://api.openai.com"))
            with pytest.raises(LLMServiceError):
                submit_candidate_answer(
                    db,
                    sess_a["id"],
                    SubmitAnswerRequest(question_id=q1["id"], answer_text="My real answer"),
                    settings,
                    openai_client=_failing_openai_client(conn_err),
                )
            db.expire_all()
            reloaded = db.get(InterviewSessionRecord, sess_a["id"])
            assert reloaded.current_question_position == 1
            saved_ans = db.query(InterviewAnswerRecord).filter(
                InterviewAnswerRecord.session_id == sess_a["id"]
            ).all()
            assert len(saved_ans) == 0
        finally:
            db.close()

        # 6. Submit Q1 answer -> advances to Q2
        ans1_resp = client.post(
            f"/api/v1/interviews/sessions/{sess_a['id']}/answer",
            json={
                "question_id": q1["id"],
                "answer_text": "In FastAPI, Pydantic models validate incoming JSON payloads automatically and return 422 on schema errors.",
            },
        )
        assert ans1_resp.status_code == 200, ans1_resp.text
        turn2 = ans1_resp.json()
        assert turn2["session"]["current_question_position"] == 2
        assert turn2["active_question"]["id"] == q2_id
        assert turn2["progress"]["answered_questions"] == 1
        print(
            f"[Phase 5 Answer->Q2] tokens={turn2['llm_tokens_used']} latency_ms={turn2['llm_latency_ms']}"
        )

        # 7. Submit Q2 answer -> completes session automatically
        ans2_resp = client.post(
            f"/api/v1/interviews/sessions/{sess_a['id']}/answer",
            json={
                "question_id": q2_id,
                "answer_text": "PostgreSQL indexes like B-Tree speed up WHERE and JOIN lookups at the cost of extra write overhead.",
            },
        )
        assert ans2_resp.status_code == 200, ans2_resp.text
        turn3 = ans2_resp.json()
        assert turn3["session"]["status"] == "COMPLETED"
        assert turn3["active_question"] is None
        assert turn3["interviewer_utterance"]["utterance_type"] == "closing"
        assert turn3["progress"]["completion_percentage"] == 100.0
        print(
            f"[Phase 5 Closing] tokens={turn3['llm_tokens_used']} latency_ms={turn3['llm_latency_ms']}"
        )

        # 8. Invalid transitions on COMPLETED session
        assert client.post(f"/api/v1/interviews/sessions/{sess_a['id']}/resume").status_code == 409
        assert client.post(f"/api/v1/interviews/sessions/{sess_a['id']}/start").status_code == 409
        assert (
            client.post(
                f"/api/v1/interviews/sessions/{sess_a['id']}/answer",
                json={"question_id": q2_id, "answer_text": "Extra answer"},
            ).status_code
            == 409
        )

        # 9. Verify conversation history & session isolation (Session B has 0 messages)
        hist_a = client.get(f"/api/v1/interviews/sessions/{sess_a['id']}/history").json()
        hist_b = client.get(f"/api/v1/interviews/sessions/{sess_b['id']}/history").json()
        assert len(hist_a) == 5  # Q1 intro + A1 + Q2 transition + A2 + closing
        assert [m["turn_number"] for m in hist_a] == [1, 2, 3, 4, 5]
        assert len(hist_b) == 0

        # End/Cancel Session B
        end_b = client.post(
            f"/api/v1/interviews/sessions/{sess_b['id']}/end",
            json={"cancel": True, "reason": "Test cleanup"},
        )
        assert end_b.status_code == 200
        assert end_b.json()["status"] == "CANCELLED"
    finally:
        _cleanup_phase5(resume_id)
