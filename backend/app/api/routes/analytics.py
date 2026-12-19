"""Advanced Performance Analytics, Readiness & Roadmap API Routes (Phase 14)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.analytics import (
    AnalyticsOverviewResponse,
    CategoryAnalyticsItem,
    FairSessionComparisonResponse,
    MistakePatternItem,
    ReadinessAssessmentResponse,
    RoadmapItemResponse,
    RoadmapStatusUpdateRequest,
    SessionTrendPoint,
)
from backend.app.services.analytics.performance_service import (
    compare_two_sessions_fairly,
    compute_category_analytics,
    compute_session_trends,
    load_candidate_dataset,
)
from backend.app.services.analytics.readiness_service import assess_interview_readiness
from backend.app.services.analytics.roadmap_service import (
    build_analytics_overview_and_snapshot,
    sync_preparation_roadmap,
    update_roadmap_item_status,
)
from backend.app.services.analytics.weakness_service import detect_mistake_patterns

router = APIRouter(prefix="/api/v1/analytics", tags=["Analytics & Readiness"])


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get deterministic performance analytics overview",
)
def get_analytics_overview(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalyticsOverviewResponse:
    return build_analytics_overview_and_snapshot(
        db=db,
        candidate_session_id=candidate_session_id,
        settings=settings,
        target_role=target_role,
        persist_snapshot=False,
    )


@router.get(
    "/categories",
    response_model=list[CategoryAnalyticsItem],
    summary="Get category-wise analytics (filtering insufficient categories unless requested)",
)
def get_category_analytics(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    include_insufficient: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[CategoryAnalyticsItem]:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    return compute_category_analytics(
        dataset.reliable_samples,
        settings,
        include_insufficient=include_insufficient,
    )


@router.get(
    "/trends",
    response_model=list[SessionTrendPoint],
    summary="Get chronological interview progress trend points",
)
def get_historical_trends(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SessionTrendPoint]:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    return compute_session_trends(dataset)


@router.get(
    "/compare",
    response_model=FairSessionComparisonResponse,
    summary="Fairly compare two completed interview attempts",
)
def compare_attempts(
    candidate_session_id: str = Query(..., min_length=1),
    session_a_id: str = Query(..., min_length=1),
    session_b_id: str = Query(..., min_length=1),
    db: Session = Depends(get_db),
) -> FairSessionComparisonResponse:
    return compare_two_sessions_fairly(
        db=db,
        candidate_session_id=candidate_session_id,
        session_a_id=session_a_id,
        session_b_id=session_b_id,
    )


@router.get(
    "/mistakes",
    response_model=list[MistakePatternItem],
    summary="Detect recurring mistakes and missing-concept patterns",
)
def get_mistake_patterns(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[MistakePatternItem]:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    return detect_mistake_patterns(dataset.reliable_samples, settings)


@router.get(
    "/readiness",
    response_model=ReadinessAssessmentResponse,
    summary="Get evidence-based interview readiness assessment",
)
def get_readiness_assessment(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ReadinessAssessmentResponse:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    return assess_interview_readiness(
        db=db,
        dataset=dataset,
        candidate_session_id=candidate_session_id,
        settings=settings,
        target_role=target_role,
    )


@router.get(
    "/roadmap",
    response_model=list[RoadmapItemResponse],
    summary="Get personalized, prioritized preparation roadmap",
)
def get_preparation_roadmap(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> list[RoadmapItemResponse]:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    weaknesses = detect_mistake_patterns(dataset.reliable_samples, settings)
    readiness = assess_interview_readiness(
        db,
        dataset,
        candidate_session_id,
        settings,
        target_role=target_role,
    )
    return sync_preparation_roadmap(
        db=db,
        candidate_session_id=candidate_session_id,
        dataset=dataset,
        weaknesses=weaknesses,
        readiness=readiness,
        settings=settings,
        target_role=target_role,
    )


@router.patch(
    "/roadmap/{item_id}",
    response_model=RoadmapItemResponse,
    summary="Update preparation roadmap item completion status",
)
def patch_roadmap_status(
    item_id: str,
    request: RoadmapStatusUpdateRequest,
    db: Session = Depends(get_db),
) -> RoadmapItemResponse:
    return update_roadmap_item_status(
        db=db,
        item_id=item_id,
        completion_status=request.completion_status,
        candidate_session_id=request.candidate_session_id,
    )


@router.post(
    "/refresh",
    response_model=AnalyticsOverviewResponse,
    summary="Recompute and persist an analytics & readiness snapshot",
)
def refresh_analytics(
    candidate_session_id: str = Query(..., min_length=1),
    target_role: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnalyticsOverviewResponse:
    return build_analytics_overview_and_snapshot(
        db=db,
        candidate_session_id=candidate_session_id,
        settings=settings,
        target_role=target_role,
        persist_snapshot=True,
    )
