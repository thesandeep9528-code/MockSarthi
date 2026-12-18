"""Tests for Phase 6: Intelligent Answer Evaluation Engine."""

import uuid
from types import SimpleNamespace

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.exceptions import (
    EvaluationStateError,
    EvaluationValidationError,
    LLMServiceError,
)
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.evaluation import (
    BaseLLMEvaluationOutput,
    BehavioralLLMEvaluationOutput,
    BehavioralSTARDetails,
    CodingEvaluationDetails,
    CodingLLMEvaluationOutput,
    DimensionScores,
)
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.evaluation.evaluator import (
    _select_schema_for_category,
    evaluate_answer_with_openai,
)
from backend.app.services.evaluation.service import (
    evaluate_submitted_answer,
    get_evaluation_by_answer,
    retry_failed_evaluation,
)
from backend.app.services.evaluation.strategy import (
    CATEGORY_WEIGHT_PROFILES,
    calculate_weighted_score,
    get_category_weights,
    validate_weights,
)


def _mock_openai(parsed=None, error=None, refusal=None, finish_reason="stop"):
    class _FakeCompletions:
        def parse(self, **kwargs):
            if error is not None:
                raise error
            msg = SimpleNamespace(parsed=parsed, refusal=refusal)
            choice = SimpleNamespace(message=msg, finish_reason=finish_reason)
            usage = SimpleNamespace(prompt_tokens=120, completion_tokens=80, total_tokens=200)
            return SimpleNamespace(choices=[choice], usage=usage)

    return SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))


def _make_base_output(scores: DimensionScores, summary: str, confidence: str = "high", **kwargs):
    return BaseLLMEvaluationOutput(
        dimension_scores=scores,
        evaluation_confidence=confidence,
        summary=summary,
        strengths=kwargs.get("strengths", []),
        incorrect_statements=kwargs.get("incorrect_statements", []),
        missing_concepts=kwargs.get("missing_concepts", []),
        explanations_of_gaps=kwargs.get("explanations_of_gaps", []),
        improvement_suggestions=kwargs.get("improvement_suggestions", []),
        expected_answer_points=kwargs.get("expected_answer_points", ["Core concept"]),
        ideal_answer=kwargs.get("ideal_answer", "A concise, accurate explanation."),
        evidence_and_reasoning=kwargs.get("evidence_and_reasoning", "Grounded in candidate answer."),
        limitations=kwargs.get("limitations", []),
    )


def _seed_session_question_answer(
    category: str = "Technical",
    answer_text: str = "Sample answer",
    question_text: str = "Explain how indexes speed up SQL queries.",
    coding_spec=None,
) -> tuple[str, str, str, str]:
    """Seed resume -> qset -> question -> session -> answer in PostgreSQL.

    Returns (resume_id, session_id, question_id, answer_id).
    """
    init_db()
    resume_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    question_id = str(uuid.uuid4())
    session_id = str(uuid.uuid4())
    answer_id = str(uuid.uuid4())

    profile = CandidateProfile(
        education=[EducationItem(degree="B.Tech CSE", institution="NIT", graduation_year="2025")],
        skills=SkillsProfile(programming_languages=["Python", "SQL"], frameworks=["FastAPI"]),
        projects=[
            ProjectItem(
                project_name="MockAPI",
                description="Built a FastAPI + PostgreSQL REST API.",
                technologies_used=["Python", "FastAPI", "PostgreSQL"],
                stated_contribution="Implemented SQLAlchemy models and endpoints.",
                source_page=1,
            )
        ],
    )

    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id="phase6-test",
                original_filename="phase6.pdf",
                file_path="storage/resumes/phase6.pdf",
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
                session_id="phase6-test",
                target_role="Backend Intern",
                category=category,
                difficulty="Medium",
                requested_question_count=1,
                duration_minutes=15,
                generation_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()

        db.add(
            GeneratedQuestionRecord(
                id=question_id,
                question_set_id=qset_id,
                order_index=1,
                question_text=question_text,
                category=category,
                subcategory="Core",
                difficulty="Medium",
                question_type=category,
                source_context="resume",
                estimated_time_minutes=10,
                coding_spec=coding_spec,
                interviewer_guidance={
                    "interview_objective": "Assess accurate understanding.",
                    "evaluation_criteria": ["Secret criterion: B-Tree vs full table scan"],
                    "follow_up_suggestions": ["Ask about write overhead"],
                    "cognitive_level": "Understanding",
                    "adaptive_metadata": {"adaptive_ready": True, "difficulty_tier_numeric": 2},
                },
            )
        )
        db.flush()

        db.add(
            InterviewSessionRecord(
                id=session_id,
                candidate_session_id="phase6-test",
                question_set_id=qset_id,
                resume_id=resume_id,
                target_role="Backend Intern",
                category=category,
                difficulty="Medium",
                communication_mode="text",
                status="IN_PROGRESS",
                current_question_position=1,
                total_questions=1,
                duration_minutes=15,
            )
        )
        db.flush()

        db.add(
            InterviewAnswerRecord(
                id=answer_id,
                session_id=session_id,
                question_id=question_id,
                answer_content=answer_text,
                submission_status="submitted",
            )
        )
        db.commit()
    finally:
        db.close()

    return resume_id, session_id, question_id, answer_id


def _cleanup_resume(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def test_category_weights_sum_to_100_and_differ() -> None:
    for cat, weights in CATEGORY_WEIGHT_PROFILES.items():
        total = (
            weights.technical_accuracy
            + weights.conceptual_understanding
            + weights.problem_solving_and_reasoning
            + weights.completeness
            + weights.communication_clarity
        )
        assert total == pytest.approx(100.0), f"{cat} weights sum to {total}"

    assert get_category_weights("Technical").technical_accuracy > get_category_weights("HR").technical_accuracy
    assert get_category_weights("HR").communication_clarity > get_category_weights("Coding").communication_clarity

    with pytest.raises(EvaluationValidationError):
        validate_weights(
            {
                "technical_accuracy": 50,
                "conceptual_understanding": 50,
                "problem_solving_and_reasoning": 10,
                "completeness": 0,
                "communication_clarity": 0,
            }
        )

    # Same raw dimension scores yield different weighted overall scores by category
    scores = DimensionScores(
        technical_accuracy=90,
        conceptual_understanding=80,
        problem_solving_and_reasoning=70,
        completeness=40,
        communication_clarity=30,
    )
    tech_score = calculate_weighted_score(scores, get_category_weights("Technical"))
    hr_score = calculate_weighted_score(scores, get_category_weights("HR"))
    assert tech_score > hr_score


def test_schema_selection_per_category() -> None:
    assert _select_schema_for_category("Coding") is CodingLLMEvaluationOutput
    assert _select_schema_for_category("Behavioral") is BehavioralLLMEvaluationOutput
    assert _select_schema_for_category("Technical") is BaseLLMEvaluationOutput
    assert _select_schema_for_category("HR") is BaseLLMEvaluationOutput
    assert _select_schema_for_category("Project-Based") is BaseLLMEvaluationOutput


@pytest.mark.parametrize(
    "label,scores,confidence",
    [
        ("correct_technical", DimensionScores(technical_accuracy=95, conceptual_understanding=90, problem_solving_and_reasoning=85, completeness=90, communication_clarity=88), "high"),
        ("partially_correct", DimensionScores(technical_accuracy=60, conceptual_understanding=55, problem_solving_and_reasoning=50, completeness=45, communication_clarity=70), "medium"),
        ("incorrect", DimensionScores(technical_accuracy=10, conceptual_understanding=15, problem_solving_and_reasoning=10, completeness=20, communication_clarity=50), "high"),
        ("irrelevant", DimensionScores(technical_accuracy=0, conceptual_understanding=0, problem_solving_and_reasoning=0, completeness=0, communication_clarity=30), "high"),
        ("long_but_incorrect", DimensionScores(technical_accuracy=15, conceptual_understanding=15, problem_solving_and_reasoning=10, completeness=20, communication_clarity=40), "high"),
        ("concise_but_correct", DimensionScores(technical_accuracy=92, conceptual_understanding=88, problem_solving_and_reasoning=85, completeness=85, communication_clarity=95), "high"),
        ("alternative_valid_solution", DimensionScores(technical_accuracy=90, conceptual_understanding=90, problem_solving_and_reasoning=88, completeness=85, communication_clarity=85), "high"),
    ],
)
def test_evaluator_output_validation_across_answer_profiles(label: str, scores: DimensionScores, confidence: str) -> None:
    settings = get_settings()
    mock_out = _make_base_output(scores=scores, summary=f"Evaluated: {label}", confidence=confidence)
    dim, conf, fb, usage, latency, model_name = evaluate_answer_with_openai(
        question_category="Technical",
        question_text="Explain database indexing.",
        question_subcategory="Databases",
        question_difficulty="Medium",
        question_type="Conceptual",
        candidate_answer="Candidate answer text",
        hidden_criteria=["B-Tree structure", "Write overhead"],
        interview_objective="Check DB understanding.",
        settings=settings,
        openai_client=_mock_openai(parsed=mock_out),
    )
    overall = calculate_weighted_score(dim, get_category_weights("Technical"))
    assert 0.0 <= overall <= 100.0
    assert conf == confidence
    assert fb.coding_details is None
    assert fb.behavioral_star is None
    assert usage["total_tokens"] == 200


def test_coding_and_behavioral_specialized_outputs() -> None:
    settings = get_settings()

    coding_out = CodingLLMEvaluationOutput(
        dimension_scores=DimensionScores(
            technical_accuracy=75,
            conceptual_understanding=80,
            problem_solving_and_reasoning=75,
            completeness=60,
            communication_clarity=80,
        ),
        evaluation_confidence="high",
        summary="Valid alternative approach, missed empty array edge case.",
        strengths=["Used a clean O(n) hash map approach."],
        incorrect_statements=[],
        missing_concepts=["Empty input guard"],
        explanations_of_gaps=["Raises IndexError when input list is empty."],
        improvement_suggestions=["Check `if not nums:` before iterating."],
        expected_answer_points=["O(n) time hash map"],
        ideal_answer="Check empty input then iterate once with a dict.",
        evidence_and_reasoning="Code handles positive and negative ints but skips empty input.",
        coding_details=CodingEvaluationDetails(
            logic_correctness="Correct for non-empty arrays.",
            edge_case_handling="Missing empty array check.",
            time_complexity="O(n)",
            space_complexity="O(n)",
            optimization_opportunities=["Already optimal time complexity."],
            corrected_or_improved_solution="if not nums: return []",
        ),
    )
    _, _, fb_code, _, _, _ = evaluate_answer_with_openai(
        question_category="Coding",
        question_text="Two Sum",
        question_subcategory="Hash Map",
        question_difficulty="Easy",
        question_type="Coding",
        candidate_answer="def two_sum(nums, target): ...",
        hidden_criteria=["O(n) time", "Edge cases"],
        interview_objective="Check coding skill.",
        settings=settings,
        coding_spec={"problem_statement": "Find two indices."},
        openai_client=_mock_openai(parsed=coding_out),
    )
    assert fb_code.coding_details is not None
    assert fb_code.coding_details.time_complexity == "O(n)"
    assert fb_code.behavioral_star is None

    beh_out = BehavioralLLMEvaluationOutput(
        dimension_scores=DimensionScores(
            technical_accuracy=80,
            conceptual_understanding=75,
            problem_solving_and_reasoning=80,
            completeness=70,
            communication_clarity=85,
        ),
        evaluation_confidence="medium",
        summary="Good Situation/Action, missing measurable Result.",
        strengths=["Clear personal ownership."],
        incorrect_statements=[],
        missing_concepts=["Quantified Result"],
        explanations_of_gaps=["Did not state the outcome metric."],
        improvement_suggestions=["Add the final outcome."],
        expected_answer_points=["STAR completeness"],
        ideal_answer="Include situation, task, specific action, and concrete result.",
        evidence_and_reasoning="Described conflict and mediation but omitted outcome.",
        behavioral_star=BehavioralSTARDetails(
            situation="Disagreement on API schema during sprint.",
            task="Align backend and frontend teammates.",
            action="Facilitated a short design review with examples.",
            result=None,
            missing_star_elements=["Result"],
        ),
    )
    _, _, fb_beh, _, _, _ = evaluate_answer_with_openai(
        question_category="Behavioral",
        question_text="Tell me about a conflict you resolved.",
        question_subcategory="Conflict",
        question_difficulty="Medium",
        question_type="STAR-Behavioral",
        candidate_answer="During our sprint we disagreed on API schema so I ran a review.",
        hidden_criteria=["STAR structure"],
        interview_objective="Assess conflict resolution.",
        settings=settings,
        openai_client=_mock_openai(parsed=beh_out),
    )
    assert fb_beh.behavioral_star is not None
    assert "Result" in fb_beh.behavioral_star.missing_star_elements
    assert fb_beh.coding_details is None


def test_empty_answer_deterministic_zero_no_llm_call() -> None:
    resume_id, session_id, _, answer_id = _seed_session_question_answer(
        category="Technical",
        answer_text="   ",
    )
    try:
        db = get_session_factory()()
        try:
            res = evaluate_submitted_answer(
                db,
                answer_id,
                get_settings(),
                session_id=session_id,
                openai_client=_mock_openai(error=RuntimeError("LLM must not be called")),
            )
            assert res.evaluation_status == "completed"
            assert res.overall_score == 0.0
            assert res.model_name == "deterministic-empty-guard"
            assert res.total_tokens == 0
        finally:
            db.close()
    finally:
        _cleanup_resume(resume_id)


def test_duplicate_prevention_session_isolation_and_failed_retry() -> None:
    resume_id, session_id, _, answer_id = _seed_session_question_answer(
        category="Project-Based",
        answer_text="I built MockAPI using FastAPI and PostgreSQL.",
        question_text="Explain your MockAPI architecture.",
    )
    settings = get_settings()
    try:
        db = get_session_factory()()
        try:
            # 1. Session isolation check
            with pytest.raises(Exception) as exc_info:
                evaluate_submitted_answer(db, answer_id, settings, session_id="wrong-session-id")
            assert getattr(exc_info.value, "status_code", None) == 403

            # 2. Simulate OpenAI failure -> marks evaluation as 'failed' without fabricating score
            req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
            rate_err = openai.RateLimitError("rate limit", response=httpx.Response(429, request=req), body=None)
            with pytest.raises(LLMServiceError):
                evaluate_submitted_answer(
                    db,
                    answer_id,
                    settings,
                    session_id=session_id,
                    openai_client=_mock_openai(error=rate_err),
                )

            failed_rec = get_evaluation_by_answer(db, answer_id, session_id=session_id)
            assert failed_rec.evaluation_status == "failed"
            assert failed_rec.overall_score is None

            # 3. Normal non-retry call on failed eval raises 409
            with pytest.raises(EvaluationStateError):
                evaluate_submitted_answer(db, answer_id, settings, session_id=session_id)

            # 4. Safe retry succeeds
            good_out = _make_base_output(
                scores=DimensionScores(
                    technical_accuracy=85,
                    conceptual_understanding=80,
                    problem_solving_and_reasoning=75,
                    completeness=80,
                    communication_clarity=85,
                ),
                summary="Solid project explanation supported by resume.",
            )
            retried = retry_failed_evaluation(
                db,
                answer_id,
                settings,
                session_id=session_id,
                openai_client=_mock_openai(parsed=good_out),
            )
            assert retried.evaluation_status == "completed"
            assert retried.attempt_count == 2
            assert retried.overall_score is not None

            # 5. Duplicate evaluation on completed eval is blocked (409)
            with pytest.raises(EvaluationStateError):
                retry_failed_evaluation(
                    db,
                    answer_id,
                    settings,
                    session_id=session_id,
                    openai_client=_mock_openai(parsed=good_out),
                )
        finally:
            db.close()
    finally:
        _cleanup_resume(resume_id)


def test_invalid_llm_structured_output_raises_error() -> None:
    settings = get_settings()
    with pytest.raises(LLMServiceError, match="incomplete or malformed"):
        evaluate_answer_with_openai(
            question_category="HR",
            question_text="Why this internship?",
            question_subcategory="Motivation",
            question_difficulty="Easy",
            question_type="HR",
            candidate_answer="I enjoy building backend APIs.",
            hidden_criteria=["Clarity"],
            interview_objective="Check motivation.",
            settings=settings,
            openai_client=_mock_openai(parsed=None),
        )


def test_live_end_to_end_answer_submission_and_evaluation(client: TestClient) -> None:
    """Real PostgreSQL + OpenAI API integration test for Phase 6."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 6 test.")

    resume_id, session_id, question_id, answer_id = _seed_session_question_answer(
        category="Technical",
        answer_text=(
            "Database indexes like B-Trees allow PostgreSQL to locate matching rows in logarithmic time "
            "instead of performing a sequential full table scan, though they add extra storage and write "
            "overhead on INSERT, UPDATE, and DELETE operations."
        ),
        question_text="Explain how indexes speed up SQL queries and what trade-offs they introduce.",
    )
    try:
        # Evaluate via API
        resp = client.post(f"/api/v1/evaluations/answers/{answer_id}?session_id={session_id}")
        assert resp.status_code == 201, resp.text
        data = resp.json()
        assert data["evaluation_status"] == "completed"
        assert data["overall_score"] is not None
        assert data["overall_score"] >= 60.0
        assert "Secret criterion" not in str(data["feedback"])
        print(
            f"\n[Phase 6 Live Eval] score={data['overall_score']} confidence={data['evaluation_confidence']} "
            f"tokens={data['total_tokens']} latency_ms={data['latency_ms']} "
            f"summary={data['feedback']['summary']}"
        )

        # Duplicate call must return 409
        dup_resp = client.post(f"/api/v1/evaluations/answers/{answer_id}?session_id={session_id}")
        assert dup_resp.status_code == 409

        # Get by answer
        get_resp = client.get(f"/api/v1/evaluations/answers/{answer_id}?session_id={session_id}")
        assert get_resp.status_code == 200
        assert get_resp.json()["id"] == data["id"]

        # Get all for session
        sess_resp = client.get(f"/api/v1/evaluations/sessions/{session_id}")
        assert sess_resp.status_code == 200
        assert len(sess_resp.json()) == 1
    finally:
        _cleanup_resume(resume_id)
