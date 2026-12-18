"""Tests for Phase 8: Intelligent Contextual Follow-up Engine."""

import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings, get_settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.adaptive import AdaptiveDifficultyStateRecord
from backend.app.models.followup import FollowUpQuestionRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.followup import LLMFollowUpDecisionOutput
from backend.app.schemas.interview import LLMInterviewerTurnOutput, SubmitAnswerRequest
from backend.app.schemas.resume import CandidateProfile, EducationItem, ProjectItem, SkillsProfile
from backend.app.services.followup_generation_service import (
    decide_and_generate_followup,
    list_question_followups,
    list_session_followups,
)
from backend.app.services.interview.controller import submit_candidate_answer


def _settings(**overrides) -> Settings:
    defaults = dict(
        openai_api_key="sk-test-key",
        followup_auto_enabled=True,
        max_followups_per_question=2,
        max_followups_per_session=5,
        max_followup_depth=2,
        min_remaining_minutes_for_followup=2,
        followup_duplicate_similarity_threshold=0.84,
        evaluation_auto_on_submit=False,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _mock_openai_followup(decision: LLMFollowUpDecisionOutput | None = None, error: Exception | None = None):
    class _FakeCompletions:
        def parse(self, **kwargs):
            if error is not None:
                raise error
            msg = SimpleNamespace(parsed=decision, refusal=None)
            choice = SimpleNamespace(message=msg, finish_reason="stop")
            usage = SimpleNamespace(prompt_tokens=150, completion_tokens=60, total_tokens=210)
            return SimpleNamespace(choices=[choice], usage=usage)

    return SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))


def _seed_phase8_session(
    category: str = "Technical",
    difficulty: str = "Medium",
    duration_minutes: int = 30,
    started_minutes_ago: int = 5,
    question_count: int = 2,
) -> tuple[str, str, str, list[str]]:
    init_db()
    resume_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    q_ids: list[str] = []

    profile = CandidateProfile(
        education=[EducationItem(degree="B.Tech CSE", institution="NIT", graduation_year="2025")],
        skills=SkillsProfile(programming_languages=["Python", "SQL"], frameworks=["FastAPI"]),
        projects=[
            ProjectItem(
                project_name="MockAPI",
                description="Built a FastAPI + PostgreSQL REST API with Redis caching.",
                technologies_used=["Python", "FastAPI", "PostgreSQL", "Redis"],
                stated_contribution="Designed REST APIs and caching.",
                source_page=1,
            )
        ],
    )

    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id="phase8-test",
                original_filename="phase8.pdf",
                file_path="storage/resumes/phase8.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI PostgreSQL Redis MockAPI.",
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
                session_id="phase8-test",
                target_role="Backend Intern",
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
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=f"Original {category} Question {idx}: Explain caching and database consistency in MockAPI.",
                    category=category,
                    subcategory="Python" if category == "Technical" else category,
                    difficulty="Medium" if difficulty == "Adaptive" else difficulty,
                    question_type=category,
                    related_skill="Python" if category == "Technical" else category,
                    source_context="resume",
                    estimated_time_minutes=10,
                    interviewer_guidance={
                        "interview_objective": "Check depth.",
                        "evaluation_criteria": ["Secret internal criterion: cache invalidation"],
                        "follow_up_suggestions": ["Ask about TTL"],
                        "cognitive_level": "Analyzing",
                        "adaptive_metadata": {"adaptive_ready": True, "difficulty_tier_numeric": 2},
                    },
                )
            )
        db.flush()

        db.add(
            InterviewSessionRecord(
                id=session_id,
                candidate_session_id="phase8-test",
                question_set_id=qset_id,
                resume_id=resume_id,
                target_role="Backend Intern",
                category=category,
                difficulty=difficulty,
                communication_mode="text",
                status="IN_PROGRESS",
                current_question_position=1,
                total_questions=question_count,
                duration_minutes=duration_minutes,
                started_at=datetime.now(timezone.utc) - timedelta(minutes=started_minutes_ago),
            )
        )
        db.commit()
    finally:
        db.close()

    return resume_id, qset_id, session_id, q_ids


def _cleanup_phase8(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


@pytest.mark.parametrize(
    "category,ftype,q_text",
    [
        ("Technical", "Deep-dive", "You mentioned Redis caching—how do you prevent stale cache reads after DB updates?"),
        ("Project-Based", "Challenge", "In MockAPI, what trade-offs led you to choose Redis over in-memory caching?"),
        ("Coding", "Alternative approach", "Could you optimize your solution's space complexity from O(n) to O(1)?"),
        ("HR", "Clarification", "What specifically drew you to backend engineering over other domains?"),
        ("Behavioral", "Why/How", "What was the measurable outcome after you mediated that sprint disagreement?"),
    ],
)
def test_followup_types_and_categories(category: str, ftype: str, q_text: str) -> None:
    resume_id, _, session_id, q_ids = _seed_phase8_session(category=category, difficulty="Medium")
    cfg = _settings()
    try:
        db = get_session_factory()()
        try:
            sess = db.get(InterviewSessionRecord, session_id)
            orig_q = db.get(GeneratedQuestionRecord, q_ids[0])
            decision = LLMFollowUpDecisionOutput(
                should_generate_followup=True,
                followup_question_text=q_text,
                followup_type=ftype,
                target_concept=category,
                reason_for_asking="Candidate made a specific claim needing depth.",
                expected_response_focus="Concrete mechanism and trade-offs.",
                priority="high",
                context_evidence="Candidate mentioned Redis caching.",
                estimated_response_time_minutes=3,
            )
            res = decide_and_generate_followup(
                db=db,
                session_record=sess,
                original_question=orig_q,
                answer_text="I used Redis caching in MockAPI to speed up reads.",
                settings=cfg,
                openai_client=_mock_openai_followup(decision),
            )
            assert res.should_generate_followup is True
            assert res.followup_type == ftype
            assert res.difficulty == "Medium"
            assert res.reason_for_asking is None  # Hidden when include_internal=False
            assert res.followup_id is not None
        finally:
            db.close()
    finally:
        _cleanup_phase8(resume_id)


def test_no_followup_when_sufficient_duplicate_or_limits_exceeded() -> None:
    resume_id, _, session_id, q_ids = _seed_phase8_session(
        category="Technical",
        difficulty="Hard",
        duration_minutes=30,
        started_minutes_ago=5,
    )
    try:
        db = get_session_factory()()
        try:
            sess = db.get(InterviewSessionRecord, session_id)
            orig_q = db.get(GeneratedQuestionRecord, q_ids[0])

            # 1. Sufficient answer -> should_generate_followup=False
            no_need = LLMFollowUpDecisionOutput(
                should_generate_followup=False,
                reason_for_asking="Answer already covered all aspects thoroughly.",
                context_evidence="Complete explanation.",
            )
            res_skip = decide_and_generate_followup(
                db, sess, orig_q, "Complete answer.", _settings(),
                openai_client=_mock_openai_followup(no_need),
            )
            assert res_skip.should_generate_followup is False
            assert res_skip.generation_status == "skipped"

            # 2. Duplicate suppression (same text as original question)
            dup_out = LLMFollowUpDecisionOutput(
                should_generate_followup=True,
                followup_question_text=orig_q.question_text,
                followup_type="Clarification",
                reason_for_asking="Clarify.",
                context_evidence="Vague.",
            )
            res_dup = decide_and_generate_followup(
                db, sess, orig_q, "Short answer.", _settings(),
                openai_client=_mock_openai_followup(dup_out),
            )
            assert res_dup.should_generate_followup is False

            # 3. Remaining time enforcement -> skips without calling LLM
            sess.started_at = datetime.now(timezone.utc) - timedelta(minutes=29)
            db.commit()
            res_time = decide_and_generate_followup(
                db, sess, orig_q, "Answer.", _settings(min_remaining_minutes_for_followup=2),
                openai_client=_mock_openai_followup(error=RuntimeError("Must not call LLM")),
            )
            assert res_time.should_generate_followup is False
            assert "Insufficient remaining interview time" in res_time.context_evidence

            # Restore time & test per-question limit & depth limit
            sess.started_at = datetime.now(timezone.utc) - timedelta(minutes=5)
            db.commit()

            good_f = LLMFollowUpDecisionOutput(
                should_generate_followup=True,
                followup_question_text="How would you handle cache stampede under high concurrency?",
                followup_type="Challenge",
                target_concept="Concurrency",
                reason_for_asking="Probe scaling.",
                context_evidence="Mentioned Redis.",
            )
            res_1 = decide_and_generate_followup(
                db, sess, orig_q, "Used Redis.", _settings(max_followups_per_question=1),
                openai_client=_mock_openai_followup(good_f),
            )
            assert res_1.should_generate_followup is True
            assert res_1.difficulty == "Hard"  # Preserves fixed Hard difficulty

            # Per-question limit (1) reached -> skips without calling LLM
            res_limit = decide_and_generate_followup(
                db, sess, orig_q, "Another answer.", _settings(max_followups_per_question=1),
                openai_client=_mock_openai_followup(error=RuntimeError("Must not call LLM")),
            )
            assert res_limit.should_generate_followup is False
            assert "per-question follow-up limit" in res_limit.context_evidence

            # Depth limit check
            f_rec = db.get(FollowUpQuestionRecord, res_1.followup_id)
            res_depth = decide_and_generate_followup(
                db, sess, orig_q, "Depth answer.",
                _settings(max_followups_per_question=5, max_followup_depth=1),
                parent_followup=f_rec,
                openai_client=_mock_openai_followup(error=RuntimeError("Must not call LLM")),
            )
            assert res_depth.should_generate_followup is False
            assert "maximum follow-up depth" in res_depth.context_evidence
        finally:
            db.close()
    finally:
        _cleanup_phase8(resume_id)


def test_adaptive_constraint_and_api_failure_recovery() -> None:
    resume_id, _, session_id, q_ids = _seed_phase8_session(
        category="Technical",
        difficulty="Adaptive",
        question_count=2,
    )
    cfg = _settings()
    try:
        db = get_session_factory()()
        try:
            # Set Phase 7 adaptive state for Python to Hard
            db.add(
                AdaptiveDifficultyStateRecord(
                    id=str(uuid.uuid4()),
                    session_id=session_id,
                    category_key="Python",
                    current_difficulty="Hard",
                    evaluations_considered=2,
                    performance_trend="improving",
                )
            )
            db.commit()

            sess = db.get(InterviewSessionRecord, session_id)
            orig_q = db.get(GeneratedQuestionRecord, q_ids[0])
            decision = LLMFollowUpDecisionOutput(
                should_generate_followup=True,
                followup_question_text="Explain how GIL release during I/O affects async FastAPI workers.",
                followup_type="Deep-dive",
                target_concept="Python",
                reason_for_asking="Probe concurrency.",
                context_evidence="Mentioned Python.",
            )
            res = decide_and_generate_followup(
                db, sess, orig_q, "Python handles async well.", cfg,
                openai_client=_mock_openai_followup(decision),
            )
            assert res.should_generate_followup is True
            assert res.difficulty == "Hard"  # Respects Phase 7 category difficulty

            # Simulate OpenAI failure during submit_candidate_answer -> must preserve answer & advance safely
            req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            rate_err = openai.RateLimitError("rate limit", response=httpx.Response(429, request=req), body=None)
            # Clear the issued follow-up first so we test original Q1 submission + follow-up API failure
            db.query(FollowUpQuestionRecord).filter(FollowUpQuestionRecord.session_id == session_id).delete()
            db.commit()

            # Mock client: fails on follow-up parse, succeeds on interviewer turn parse
            class _SelectiveOpenAI:
                class chat:
                    class completions:
                        @staticmethod
                        def parse(**kwargs):
                            rf = kwargs.get("response_format")
                            if rf is LLMFollowUpDecisionOutput:
                                raise rate_err
                            return SimpleNamespace(
                                choices=[
                                    SimpleNamespace(
                                        message=SimpleNamespace(
                                            parsed=LLMInterviewerTurnOutput(
                                                acknowledgement="Thanks.",
                                                interviewer_message="Thanks. Moving to the next question.",
                                            ),
                                            refusal=None,
                                        ),
                                        finish_reason="stop",
                                    )
                                ],
                                usage=SimpleNamespace(total_tokens=100),
                            )

            turn = submit_candidate_answer(
                db,
                session_id,
                SubmitAnswerRequest(question_id=q_ids[0], answer_text="My valid Q1 answer."),
                cfg,
                openai_client=_SelectiveOpenAI(),
            )
            assert turn.submitted_answer is not None
            assert turn.followup_question is None
            assert turn.active_question is not None
            assert turn.active_question.id == q_ids[1]  # Safely advanced to Q2
        finally:
            db.close()
    finally:
        _cleanup_phase8(resume_id)


def test_live_followup_end_to_end_and_api_endpoints(client: TestClient) -> None:
    """Live OpenAI + PostgreSQL integration test for Phase 8 follow-up flow & API."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 8 test.")

    resume_id, _, session_id, q_ids = _seed_phase8_session(
        category="Project-Based",
        difficulty="Medium",
        question_count=2,
    )
    try:
        # 1. Submit a vague/claim-heavy answer on Q1 -> live OpenAI should generate a contextual follow-up
        ans1 = client.post(
            f"/api/v1/interviews/sessions/{session_id}/answer",
            json={
                "question_id": q_ids[0],
                "answer_text": "In MockAPI I just added Redis caching and it made everything super fast.",
            },
        )
        assert ans1.status_code == 200, ans1.text
        turn1 = ans1.json()
        assert turn1["followup_question"] is not None, "Expected contextual follow-up for vague Redis claim"
        f_q = turn1["followup_question"]
        print(
            f"\n[Phase 8 Live Follow-up] type={f_q['followup_type']} "
            f"q={f_q['question_text']}"
        )

        # Verify current-question returns the follow-up
        cur = client.get(f"/api/v1/interviews/sessions/{session_id}/current-question")
        assert cur.status_code == 200
        assert cur.json()["id"] == f_q["id"]
        assert cur.json()["question_type"].startswith("Follow-Up")

        # 2. Verify follow-up history endpoints & session isolation
        hist_resp = client.get(f"/api/v1/followups/sessions/{session_id}")
        assert hist_resp.status_code == 200
        assert len(hist_resp.json()) == 1
        assert hist_resp.json()[0]["reason_for_asking"] is None  # Hidden by default

        q_hist = client.get(f"/api/v1/followups/sessions/{session_id}/questions/{q_ids[0]}")
        assert q_hist.status_code == 200
        assert len(q_hist.json()) == 1

        # 3. Answer the follow-up question
        ans_f = client.post(
            f"/api/v1/interviews/sessions/{session_id}/answer",
            json={
                "question_id": f_q["id"],
                "answer_text": "I used cache-aside with a 60-second TTL and invalidated the key on POST/PUT writes.",
            },
        )
        assert ans_f.status_code == 200, ans_f.text
    finally:
        _cleanup_phase8(resume_id)
