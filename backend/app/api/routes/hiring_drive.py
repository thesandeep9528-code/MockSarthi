"""API routes for Multi-Round Company Hiring Simulation."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.hiring_drive import (
    AdvanceRoundResponse,
    CreateHiringDriveRequest,
    HiringDriveReportResponse,
    HiringDriveResponse,
    StartRoundResponse,
)
from backend.app.schemas.interview import CommunicationMode
from backend.app.services.hiring_drive_service import (
    create_hiring_drive,
    get_hiring_drive,
    get_hiring_drive_report,
    list_hiring_drives,
    start_or_resume_round,
    sync_and_advance_round,
)

router = APIRouter(prefix="/api/v1/hiring-drives", tags=["Multi-Round Hiring Simulation"])


@router.post("", response_model=HiringDriveResponse, status_code=status.HTTP_201_CREATED)
def create_drive_endpoint(
    request: CreateHiringDriveRequest,
    db: Session = Depends(get_db),
) -> HiringDriveResponse:
    return create_hiring_drive(db=db, request=request)


@router.get("", response_model=list[HiringDriveResponse])
def list_drives_endpoint(
    candidate_session_id: str = Query(..., min_length=1, max_length=128),
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[HiringDriveResponse]:
    return list_hiring_drives(db=db, candidate_session_id=candidate_session_id, limit=limit)


@router.get("/{drive_id}", response_model=HiringDriveResponse)
def get_drive_endpoint(
    drive_id: str,
    candidate_session_id: str = Query(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> HiringDriveResponse:
    return get_hiring_drive(db=db, drive_id=drive_id, candidate_session_id=candidate_session_id)


@router.post("/{drive_id}/rounds/{round_number}/start", response_model=StartRoundResponse)
def start_round_endpoint(
    drive_id: str,
    round_number: int,
    candidate_session_id: str = Query(..., min_length=1, max_length=128),
    communication_mode: Optional[CommunicationMode] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> StartRoundResponse:
    return start_or_resume_round(
        db=db,
        settings=settings,
        drive_id=drive_id,
        round_number=round_number,
        candidate_session_id=candidate_session_id,
        communication_mode=communication_mode,
    )


@router.post("/{drive_id}/rounds/{round_number}/advance", response_model=AdvanceRoundResponse)
def advance_round_endpoint(
    drive_id: str,
    round_number: int,
    candidate_session_id: str = Query(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> AdvanceRoundResponse:
    return sync_and_advance_round(
        db=db,
        drive_id=drive_id,
        round_number=round_number,
        candidate_session_id=candidate_session_id,
    )


@router.get("/{drive_id}/report", response_model=HiringDriveReportResponse)
def drive_report_endpoint(
    drive_id: str,
    candidate_session_id: str = Query(..., min_length=1, max_length=128),
    db: Session = Depends(get_db),
) -> HiringDriveReportResponse:
    return get_hiring_drive_report(db=db, drive_id=drive_id, candidate_session_id=candidate_session_id)
