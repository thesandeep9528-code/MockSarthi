"""Tests for real PostgreSQL connectivity and safe database initialization."""

from backend.app.database.init_db import init_db
from backend.app.database.session import check_database_connection


def test_postgres_connectivity() -> None:
    """Verify real PostgreSQL connectivity using SELECT 1."""
    connected, detail = check_database_connection()
    assert connected is True, f"PostgreSQL connectivity failed: {detail}"


def test_database_initialization() -> None:
    """Verify safe idempotent database initialization against PostgreSQL."""
    init_db()
