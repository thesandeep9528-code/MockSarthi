"""API routes for AI Personalization & Continuous Learning (Phase 17)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.personalization import (
    PersonalizationProfileResponse,
    PlanTaskStatusUpdateRequest,
    PracticeRecommendationItem,
    PreparationPlanRequest,
    PreparationPlanResponse,
    PreparationPlanTaskItem,
    TopicLearningHistoryResponse,
    TopicRetentionItem,
)
from backend.app.services.personalization_service import (
    create_or_update_preparation_plan,
    get_latest_preparation_plan,
    get_personalization_profile,
    get_practice_recommendations,
    get_topic_learning_history,
    refresh_personalization_profile,
    update_plan_task_status,
)

router = APIRouter(prefix="/api/v1/personalization", tags=["Personalization & Learning"])


@router.get("/profile", response_model=PersonalizationProfileResponse)
def get_profile_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    target_role: Optional[str] = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PersonalizationProfileResponse:
    return get_personalization_profile(db, settings, candidate_session_id, target_role=target_role)


@router.post("/profile/refresh", response_model=PersonalizationProfileResponse)
def refresh_profile_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    target_role: Optional[str] = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PersonalizationProfileResponse:
    return refresh_personalization_profile(db, settings, candidate_session_id, target_role=target_role)


@router.get("/recommendations", response_model=list[PracticeRecommendationItem])
def get_recommendations_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    target_role: Optional[str] = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[PracticeRecommendationItem]:
    return get_practice_recommendations(db, settings, candidate_session_id, target_role=target_role)


@router.get("/plan", response_model=Optional[PreparationPlanResponse])
def get_plan_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> Optional[PreparationPlanResponse]:
    return get_latest_preparation_plan(db, candidate_session_id)


@router.post("/plan", response_model=PreparationPlanResponse)
def create_plan_endpoint(
    request: PreparationPlanRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> PreparationPlanResponse:
    return create_or_update_preparation_plan(db, settings, request)


@router.patch("/plan/tasks/{task_id}", response_model=PreparationPlanTaskItem)
def update_plan_task_endpoint(
    task_id: str,
    request: PlanTaskStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> PreparationPlanTaskItem:
    return update_plan_task_status(db, task_id, request)


@router.get("/learning-history", response_model=TopicLearningHistoryResponse)
def get_learning_history_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> TopicLearningHistoryResponse:
    return get_topic_learning_history(db, candidate_session_id)


@router.get("/reassessments", response_model=list[TopicRetentionItem])
def get_reassessments_endpoint(
    candidate_session_id: str = Query(default="streamlit-local-session", min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> list[TopicRetentionItem]:
    return get_topic_learning_history(db, candidate_session_id).reassessment_recommendations
