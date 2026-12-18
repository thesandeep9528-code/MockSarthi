"""Reusable PostgreSQL database engine and session management."""

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.core.config import Settings, get_settings
from backend.app.core.logging import get_logger

logger = get_logger("database.session")


def create_db_engine(settings: Settings | None = None) -> Engine:
    """Create a SQLAlchemy Engine configured for PostgreSQL."""
    cfg = settings or get_settings()
    return create_engine(
        cfg.database_url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"connect_timeout": 5},
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the cached SQLAlchemy Engine instance."""
    settings = get_settings()
    logger.info("Initializing SQLAlchemy engine for %s", settings.masked_database_url)
    return create_db_engine(settings)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return the cached SQLAlchemy sessionmaker factory."""
    return sessionmaker(autocommit=False, autoflush=False, bind=get_engine())


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that provides a database session and closes it safely."""
    session_local = get_session_factory()
    db = session_local()
    try:
        yield db
    finally:
        db.close()


def check_database_connection(db: Session | None = None) -> tuple[bool, str]:
    """Verify real PostgreSQL connectivity by executing a lightweight SELECT 1 query."""
    try:
        if db is not None:
            db.execute(text("SELECT 1"))
        else:
            with get_engine().connect() as connection:
                connection.execute(text("SELECT 1"))
        return True, "PostgreSQL connection is healthy."
    except SQLAlchemyError as exc:
        logger.error("PostgreSQL connectivity check failed: %s", exc)
        return False, str(exc.__cause__ or exc)
    except Exception as exc:
        logger.error("Unexpected error during database connectivity check: %s", exc)
        return False, str(exc)
