"""Resume upload, analysis, and retrieval API routes."""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.resume import ResumeAnalysisResponse, ResumeSummaryResponse
from backend.app.services.resume_service import (
    get_resume_by_id,
    list_resumes,
    process_resume_upload,
)

router = APIRouter(prefix="/api/v1/resumes", tags=["Resumes"])


@router.post(
    "/upload",
    response_model=ResumeAnalysisResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and analyze a PDF resume",
)
async def upload_and_analyze_resume(
    file: UploadFile = File(...),
    session_id: Optional[str] = Form(default=None),
    force_reanalyze: bool = Form(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> ResumeAnalysisResponse:
    """Validate an uploaded PDF resume, extract text, and run GenAI profile extraction."""
    file_bytes = await file.read()
    return process_resume_upload(
        db=db,
        settings=settings,
        filename=file.filename,
        file_bytes=file_bytes,
        session_id=session_id,
        force_reanalyze=force_reanalyze,
    )


@router.get(
    "",
    response_model=list[ResumeSummaryResponse],
    summary="List uploaded resumes",
)
def get_resumes(
    session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[ResumeSummaryResponse]:
    """Return metadata for stored resumes ordered from newest to oldest."""
    return list_resumes(db=db, session_id=session_id, limit=limit)


@router.get(
    "/{resume_id}",
    response_model=ResumeAnalysisResponse,
    summary="Get extracted resume profile by ID",
)
def get_resume(
    resume_id: str,
    db: Session = Depends(get_db),
) -> ResumeAnalysisResponse:
    """Return full resume metadata and extracted CandidateProfile."""
    return get_resume_by_id(db=db, resume_id=resume_id)
