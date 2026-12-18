"""Intelligent Interview Question Generation API routes (Phase 4)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.question import (
    QuestionGenerationRequest,
    QuestionSetResponse,
    QuestionSetSummaryResponse,
)
from backend.app.services.question_service import (
    generate_question_set,
    get_question_set_by_id,
    list_question_sets,
)

router = APIRouter(prefix="/api/v1/questions", tags=["Interview Questions"])


@router.post(
    "/generate",
    response_model=QuestionSetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Generate personalized interview questions",
)
def generate_questions(
    request: QuestionGenerationRequest,
    include_guidance: bool = Query(
        default=False,
        description="Keep false for candidate-facing view; set true only for internal review.",
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> QuestionSetResponse:
    """Generate a personalized interview question set from a resume and optional JD."""
    return generate_question_set(
        db=db,
        settings=settings,
        request=request,
        include_guidance=include_guidance,
    )


@router.get(
    "/sets",
    response_model=list[QuestionSetSummaryResponse],
    summary="List saved interview question sets",
)
def get_question_sets(
    resume_id: Optional[str] = Query(default=None),
    jd_analysis_id: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[QuestionSetSummaryResponse]:
    """Return saved question sets ordered from newest to oldest."""
    return list_question_sets(
        db=db,
        resume_id=resume_id,
        jd_analysis_id=jd_analysis_id,
        session_id=session_id,
        limit=limit,
    )


@router.get(
    "/sets/{question_set_id}",
    response_model=QuestionSetResponse,
    summary="Get a saved interview question set by ID",
)
def get_question_set(
    question_set_id: str,
    include_guidance: bool = Query(
        default=False,
        description="Keep false for candidate-facing view; set true only for internal review.",
    ),
    db: Session = Depends(get_db),
) -> QuestionSetResponse:
    """Retrieve a saved question set and its questions."""
    return get_question_set_by_id(
        db=db,
        question_set_id=question_set_id,
        include_guidance=include_guidance,
    )
