"""Health-check API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.health import HealthResponse
from backend.app.services.health_service import get_health_status

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Backend and database health check")
def health_check(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> HealthResponse:
    """Return backend service status and live PostgreSQL connectivity."""
    return get_health_status(db=db, settings=settings)
