"""Answer Evaluation orchestration, persistence, validation, and safe retry service."""

import uuid
from typing import Any, Optional

from openai import OpenAI
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    DatabaseConnectionError,
    EvaluationStateError,
    EvaluationValidationError,
    MockSarthiError,
)
from backend.app.core.logging import get_logger
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.evaluation import (
    AnswerEvaluationResponse,
    DimensionScores,
    EvaluationFeedback,
)
from backend.app.schemas.resume import CandidateProfile
from backend.app.services.evaluation.evaluator import evaluate_answer_with_openai
from backend.app.services.evaluation.strategy import (
    calculate_weighted_score,
    get_category_weights,
)
from backend.app.services.interview.conversation_manager import build_bounded_llm_context

logger = get_logger("services.evaluation.service")


def _to_evaluation_response(record: AnswerEvaluationRecord) -> AnswerEvaluationResponse:
    return AnswerEvaluationResponse(
        id=record.id,
        answer_id=record.answer_id,
        question_id=record.question_id,
        session_id=record.session_id,
        overall_score=record.overall_score,
        dimension_scores=(
            DimensionScores.model_validate(record.dimension_scores)
            if record.dimension_scores
            else None
        ),
        weights_used=record.weights_used,
        feedback=(
            EvaluationFeedback.model_validate(record.feedback)
            if record.feedback
            else None
        ),
        evaluation_confidence=record.evaluation_confidence,  # type: ignore[arg-type]
        model_name=record.model_name,
        prompt_tokens=record.prompt_tokens,
        completion_tokens=record.completion_tokens,
        total_tokens=record.total_tokens,
        latency_ms=record.latency_ms,
        evaluation_status=record.evaluation_status,  # type: ignore[arg-type]
        error_message=record.error_message,
        attempt_count=record.attempt_count,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _get_answer_or_404(
    db: Session,
    answer_id: str,
    session_id: Optional[str] = None,
) -> InterviewAnswerRecord:
    try:
        answer = db.get(InterviewAnswerRecord, answer_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching answer_id=%s: %s", answer_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query answer from PostgreSQL.") from exc

    if answer is None:
        raise MockSarthiError("Submitted answer not found.", status_code=404)
    if session_id and answer.session_id != session_id:
        raise MockSarthiError("Answer does not belong to the specified session.", status_code=403)
    return answer


def _get_existing_evaluation(db: Session, answer_id: str) -> Optional[AnswerEvaluationRecord]:
    stmt = select(AnswerEvaluationRecord).where(AnswerEvaluationRecord.answer_id == answer_id)
    return db.execute(stmt).scalar_one_or_none()


def _build_resume_context_for_evaluation(
    db: Session,
    session_record: InterviewSessionRecord,
    question_category: str,
) -> Optional[dict[str, Any]]:
    """Attach resume/project context primarily for Project-Based and Technical questions."""
    if question_category not in {"Project-Based", "Technical", "Scenario-Based"}:
        return None

    resume_record = db.get(ResumeRecord, session_record.resume_id)
    if not resume_record or not resume_record.structured_profile:
        return None

    profile = CandidateProfile.model_validate(resume_record.structured_profile)
    return {
        "stated_skills": {
            "programming_languages": profile.skills.programming_languages,
            "frameworks": profile.skills.frameworks,
            "libraries": profile.skills.libraries,
            "databases": profile.skills.databases,
            "ai_ml_genai_skills": profile.skills.ai_ml_genai_skills,
            "developer_tools": profile.skills.developer_tools,
        },
        "projects": [
            {
                "project_name": p.project_name,
                "description": p.description,
                "technologies_used": p.technologies_used,
                "stated_contribution": p.stated_contribution,
                "challenges_or_achievements": p.challenges_or_achievements,
            }
            for p in profile.projects
        ],
        "experience": [
            {
                "company_name": e.company_name,
                "role": e.role,
                "duration": e.duration,
                "responsibilities": e.responsibilities,
            }
            for e in profile.experience
        ],
    }


def _evaluate_empty_answer_deterministically(
    record: AnswerEvaluationRecord,
    category: str,
) -> AnswerEvaluationRecord:
    """Handle empty/whitespace-only answers without wasting an LLM call."""
    weights = get_category_weights(category)
    dim = DimensionScores(
        technical_accuracy=0.0,
        conceptual_understanding=0.0,
        problem_solving_and_reasoning=0.0,
        completeness=0.0,
        communication_clarity=0.0,
    )
    overall = calculate_weighted_score(dim, weights)
    feedback = EvaluationFeedback(
        summary="No substantive answer was provided to evaluate.",
        strengths=[],
        incorrect_statements=[],
        missing_concepts=["A relevant response addressing the question is required."],
        explanations_of_gaps=["The submitted answer was empty or contained only whitespace."],
        improvement_suggestions=["Provide a clear, structured answer addressing the core question."],
        expected_answer_points=[],
        ideal_answer="Unable to generate an answer comparison without a candidate response.",
        evidence_and_reasoning="Deterministic zero score applied because the answer text was empty.",
        limitations=["Empty answer submitted."],
    )
    record.overall_score = overall
    record.dimension_scores = dim.model_dump()
    record.weights_used = weights.model_dump()
    record.feedback = feedback.model_dump()
    record.evaluation_confidence = "high"
    record.model_name = "deterministic-empty-guard"
    record.prompt_tokens = 0
    record.completion_tokens = 0
    record.total_tokens = 0
    record.latency_ms = 0.0
    record.evaluation_status = "completed"
    record.error_message = None
    record.attempt_count += 1
    return record


def evaluate_submitted_answer(
    db: Session,
    answer_id: str,
    settings: Settings,
    session_id: Optional[str] = None,
    allow_retry: bool = False,
    openai_client: Optional[OpenAI] = None,
) -> AnswerEvaluationResponse:
    """Evaluate a persisted answer against its question and store the result safely.

    Never allows duplicate evaluations for an already completed answer.
    Never fabricates scores when the LLM fails — records status='failed' instead.
    """
    answer = _get_answer_or_404(db, answer_id, session_id=session_id)

    question = db.get(GeneratedQuestionRecord, answer.question_id)
    if question is None:
        raise EvaluationValidationError("Cannot evaluate answer: associated question not found.")

    session_record = db.get(InterviewSessionRecord, answer.session_id)
    if session_record is None:
        raise EvaluationValidationError("Cannot evaluate answer: associated session not found.")

    existing = _get_existing_evaluation(db, answer.id)
    if existing is not None:
        if existing.evaluation_status == "completed":
            raise EvaluationStateError(
                "This answer has already been evaluated. Duplicate evaluation is not allowed."
            )
        if not allow_retry and existing.evaluation_status == "failed":
            raise EvaluationStateError(
                "Evaluation previously failed. Use the retry endpoint to re-evaluate."
            )
        eval_record = existing
    else:
        eval_record = AnswerEvaluationRecord(
            id=str(uuid.uuid4()),
            answer_id=answer.id,
            question_id=question.id,
            session_id=session_record.id,
            evaluation_status="pending",
            attempt_count=0,
        )
        try:
            db.add(eval_record)
            db.commit()
            db.refresh(eval_record)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error creating evaluation record: %s", exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to initialize evaluation record.") from exc

    if not answer.answer_content or not answer.answer_content.strip():
        try:
            _evaluate_empty_answer_deterministically(eval_record, question.category)
            db.commit()
            db.refresh(eval_record)
            return _to_evaluation_response(eval_record)
        except SQLAlchemyError as exc:
            db.rollback()
            raise DatabaseConnectionError("Failed to persist deterministic evaluation.") from exc

    guidance = question.interviewer_guidance or {}
    hidden_criteria = list(guidance.get("evaluation_criteria") or [])
    interview_objective = guidance.get("interview_objective")

    resume_context = _build_resume_context_for_evaluation(db, session_record, question.category)
    recent_context = build_bounded_llm_context(
        db,
        session_id=session_record.id,
        window_turns=min(4, settings.interview_context_window_turns),
    )

    weights = get_category_weights(question.category)

    try:
        (
            dim_scores,
            confidence,
            feedback,
            token_usage,
            latency_ms,
            model_name,
        ) = evaluate_answer_with_openai(
            question_category=question.category,
            question_text=question.question_text,
            question_subcategory=question.subcategory,
            question_difficulty=question.difficulty,
            question_type=question.question_type,
            candidate_answer=answer.answer_content,
            hidden_criteria=hidden_criteria,
            interview_objective=interview_objective,
            settings=settings,
            coding_spec=question.coding_spec,
            candidate_resume_context=resume_context,
            recent_conversation_context=recent_context,
            openai_client=openai_client,
        )
        overall_score = calculate_weighted_score(dim_scores, weights)

        eval_record.overall_score = overall_score
        eval_record.dimension_scores = dim_scores.model_dump()
        eval_record.weights_used = weights.model_dump()
        eval_record.feedback = feedback.model_dump()
        eval_record.evaluation_confidence = confidence
        eval_record.model_name = model_name
        eval_record.prompt_tokens = token_usage["prompt_tokens"]
        eval_record.completion_tokens = token_usage["completion_tokens"]
        eval_record.total_tokens = token_usage["total_tokens"]
        eval_record.latency_ms = latency_ms
        eval_record.evaluation_status = "completed"
        eval_record.error_message = None
        eval_record.attempt_count += 1

        db.commit()
        db.refresh(eval_record)
        logger.info(
            "Evaluated answer_id=%s (category=%s, score=%.2f, tokens=%s, latency_ms=%.1f)",
            answer.id,
            question.category,
            overall_score,
            token_usage["total_tokens"],
            latency_ms,
        )
        return _to_evaluation_response(eval_record)
    except MockSarthiError as exc:
        eval_record.evaluation_status = "failed"
        eval_record.error_message = exc.message
        eval_record.attempt_count += 1
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving evaluation for answer_id=%s: %s", answer.id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to save answer evaluation in PostgreSQL.") from exc


def retry_failed_evaluation(
    db: Session,
    answer_id: str,
    settings: Settings,
    session_id: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> AnswerEvaluationResponse:
    """Safely retry an evaluation that is currently in 'failed' or 'pending' state."""
    return evaluate_submitted_answer(
        db=db,
        answer_id=answer_id,
        settings=settings,
        session_id=session_id,
        allow_retry=True,
        openai_client=openai_client,
    )


def get_evaluation_by_answer(
    db: Session,
    answer_id: str,
    session_id: Optional[str] = None,
) -> AnswerEvaluationResponse:
    """Retrieve the evaluation for a specific submitted answer."""
    _get_answer_or_404(db, answer_id, session_id=session_id)
    record = _get_existing_evaluation(db, answer_id)
    if record is None:
        raise MockSarthiError("Evaluation not found for this answer.", status_code=404)
    return _to_evaluation_response(record)


def list_evaluations_for_session(
    db: Session,
    session_id: str,
) -> list[AnswerEvaluationResponse]:
    """Retrieve all evaluations belonging strictly to the given interview session."""
    session_record = db.get(InterviewSessionRecord, session_id)
    if session_record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    stmt = (
        select(AnswerEvaluationRecord)
        .where(AnswerEvaluationRecord.session_id == session_id)
        .order_by(desc(AnswerEvaluationRecord.created_at))
    )
    try:
        records = db.execute(stmt).scalars().all()
        return [_to_evaluation_response(r) for r in records]
    except SQLAlchemyError as exc:
        logger.error("Database error listing evaluations for session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query session evaluations from PostgreSQL.") from exc
