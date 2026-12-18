"""Health-check business logic."""

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.database.session import check_database_connection
from backend.app.schemas.health import DatabaseHealth, HealthResponse


def get_health_status(db: Session, settings: Settings) -> HealthResponse:
    """Evaluate backend, database, and configuration readiness."""
    db_connected, db_detail = check_database_connection(db=db)
    overall_status = "ok" if db_connected else "degraded"

    return HealthResponse(
        status=overall_status,
        app_name=settings.app_name,
        environment=settings.app_env,
        database=DatabaseHealth(connected=db_connected, detail=db_detail),
        openai_configured=settings.is_openai_configured,
    )
