"""Job Description Intelligence & Resume Matching API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.job_description import (
    JDAnalysisResponse,
    JDAnalysisSummaryResponse,
    JDAnalyzeRequest,
)
from backend.app.services.jd_service import (
    analyze_job_description,
    get_jd_analysis_by_id,
    list_jd_analyses,
)

router = APIRouter(prefix="/api/v1/jds", tags=["Job Descriptions"])


@router.post(
    "/analyze",
    response_model=JDAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Analyze a job description against a saved resume",
)
def analyze_jd(
    request: JDAnalyzeRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> JDAnalysisResponse:
    """Extract JD requirements, run hybrid resume matching, score fit, and generate prep plan."""
    return analyze_job_description(db=db, settings=settings, request=request)


@router.get(
    "",
    response_model=list[JDAnalysisSummaryResponse],
    summary="List saved job description analyses",
)
def get_jd_analyses(
    resume_id: Optional[str] = Query(default=None),
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[JDAnalysisSummaryResponse]:
    """Return saved JD analyses ordered from newest to oldest."""
    return list_jd_analyses(db=db, resume_id=resume_id, session_id=session_id, limit=limit)


@router.get(
    "/{analysis_id}",
    response_model=JDAnalysisResponse,
    summary="Get a saved job description analysis by ID",
)
def get_jd_analysis(
    analysis_id: str,
    db: Session = Depends(get_db),
) -> JDAnalysisResponse:
    """Return full JD extraction, match breakdown, and preparation report."""
    return get_jd_analysis_by_id(db=db, analysis_id=analysis_id)
