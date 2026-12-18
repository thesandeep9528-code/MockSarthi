"""Intelligent Answer Evaluation API routes (Phase 6)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.evaluation import AnswerEvaluationResponse
from backend.app.services.evaluation.service import (
    evaluate_submitted_answer,
    get_evaluation_by_answer,
    list_evaluations_for_session,
    retry_failed_evaluation,
)

router = APIRouter(prefix="/api/v1/evaluations", tags=["Answer Evaluation"])


@router.post(
    "/answers/{answer_id}",
    response_model=AnswerEvaluationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Evaluate a submitted interview answer",
)
def evaluate_answer(
    answer_id: str,
    session_id: Optional[str] = Query(
        default=None,
        description="Optional session ID to verify answer ownership.",
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnswerEvaluationResponse:
    """Trigger evaluation for a persisted answer (rejects duplicates if already completed)."""
    return evaluate_submitted_answer(
        db=db,
        answer_id=answer_id,
        settings=settings,
        session_id=session_id,
    )


@router.post(
    "/answers/{answer_id}/retry",
    response_model=AnswerEvaluationResponse,
    summary="Safely retry a failed or pending evaluation",
)
def retry_evaluation(
    answer_id: str,
    session_id: Optional[str] = Query(
        default=None,
        description="Optional session ID to verify answer ownership.",
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnswerEvaluationResponse:
    """Retry evaluation only if the existing evaluation is failed or pending."""
    return retry_failed_evaluation(
        db=db,
        answer_id=answer_id,
        settings=settings,
        session_id=session_id,
    )


@router.get(
    "/answers/{answer_id}",
    response_model=AnswerEvaluationResponse,
    summary="Retrieve evaluation for a specific answer",
)
def get_answer_evaluation(
    answer_id: str,
    session_id: Optional[str] = Query(
        default=None,
        description="Optional session ID to verify answer ownership.",
    ),
    db: Session = Depends(get_db),
) -> AnswerEvaluationResponse:
    """Return the persisted evaluation and public feedback for an answer."""
    return get_evaluation_by_answer(db=db, answer_id=answer_id, session_id=session_id)


@router.get(
    "/sessions/{session_id}",
    response_model=list[AnswerEvaluationResponse],
    summary="Retrieve all evaluations for an interview session",
)
def get_session_evaluations(
    session_id: str,
    db: Session = Depends(get_db),
) -> list[AnswerEvaluationResponse]:
    """Return all answer evaluations belonging strictly to the specified session."""
    return list_evaluations_for_session(db=db, session_id=session_id)
