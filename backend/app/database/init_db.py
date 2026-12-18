"""Safe, idempotent database initialization mechanism."""

from backend.app import models  # noqa: F401 - ensures ORM models are registered on Base.metadata
from backend.app.core.exceptions import DatabaseConnectionError
from backend.app.core.logging import get_logger
from backend.app.database.base import Base
from backend.app.database.session import check_database_connection, get_engine

logger = get_logger("database.init")


def init_db() -> None:
    """Verify PostgreSQL connectivity and safely create any missing tables."""
    is_connected, detail = check_database_connection()
    if not is_connected:
        raise DatabaseConnectionError(
            f"Cannot initialize database because PostgreSQL is unreachable: {detail}"
        )

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    logger.info(
        "Database initialization completed safely (%d table(s) registered).",
        len(Base.metadata.tables),
    )
