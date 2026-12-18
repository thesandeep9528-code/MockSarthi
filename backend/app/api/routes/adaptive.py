"""Adaptive Difficulty Engine API routes (Phase 7)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.adaptive import (
    AdaptiveDecisionResponse,
    AdaptiveStatusResponse,
    CategoryDifficultyStateResponse,
    PerformanceTrendResponse,
)
from backend.app.services.adaptive_difficulty_service import (
    get_adaptive_status,
    get_category_difficulties,
    get_decision_history,
    get_performance_trend,
)

router = APIRouter(prefix="/api/v1/adaptive", tags=["Adaptive Difficulty"])


@router.get(
    "/sessions/{session_id}",
    response_model=AdaptiveStatusResponse,
    summary="Get current adaptive difficulty status for a session",
)
def adaptive_status(
    session_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AdaptiveStatusResponse:
    """Return adaptive mode state and current difficulty per category."""
    return get_adaptive_status(db=db, session_id=session_id, settings=settings)


@router.get(
    "/sessions/{session_id}/categories",
    response_model=list[CategoryDifficultyStateResponse],
    summary="Get category-wise adaptive difficulty states",
)
def category_difficulties(
    session_id: str,
    db: Session = Depends(get_db),
) -> list[CategoryDifficultyStateResponse]:
    """Return independent difficulty tracking per category within the session."""
    return get_category_difficulties(db=db, session_id=session_id)


@router.get(
    "/sessions/{session_id}/history",
    response_model=list[AdaptiveDecisionResponse],
    summary="Get adaptive difficulty decision history",
)
def decision_history(
    session_id: str,
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[AdaptiveDecisionResponse]:
    """Return the auditable history of adaptive difficulty decisions."""
    return get_decision_history(db=db, session_id=session_id, category=category)


@router.get(
    "/sessions/{session_id}/trend",
    response_model=PerformanceTrendResponse,
    summary="Get performance trend used for adaptive difficulty decisions",
)
def performance_trend(
    session_id: str,
    category: str = Query(..., description="Category key such as Python, SQL, Backend, HR."),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PerformanceTrendResponse:
    """Return recent reliable evaluation scores and trend for a category."""
    return get_performance_trend(
        db=db,
        session_id=session_id,
        category=category,
        settings=settings,
    )
