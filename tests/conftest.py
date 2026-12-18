"""Pytest fixtures for MockSarthi Phase 1 tests."""

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.session import get_engine, get_session_factory
from backend.app.main import create_app


@pytest.fixture(autouse=True)
def reset_caches() -> None:
    """Clear settings and database caches before each test."""
    get_settings.cache_clear()
    get_engine.cache_clear()
    get_session_factory.cache_clear()


@pytest.fixture()
def client() -> TestClient:
    """Return a FastAPI TestClient for API endpoint tests."""
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client
