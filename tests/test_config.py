"""Tests for centralized configuration and environment loading."""

from backend.app.core.config import get_settings


def test_settings_load_defaults_and_mask_password(monkeypatch) -> None:
    monkeypatch.setenv("POSTGRES_USER", "testuser")
    monkeypatch.setenv("POSTGRES_PASSWORD", "supersecret")
    monkeypatch.setenv("POSTGRES_DB", "mocksarthi_test")
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:8501, http://127.0.0.1:8501")
    monkeypatch.setenv("OPENAI_API_KEY", "your_openai_api_key_here")

    get_settings.cache_clear()
    settings = get_settings()

    assert settings.app_name == "MockSarthi"
    assert "supersecret" in settings.database_url
    assert "supersecret" not in settings.masked_database_url
    assert settings.cors_origins == ["http://localhost:8501", "http://127.0.0.1:8501"]
    assert settings.is_openai_configured is False


def test_openai_configured_when_real_key_present(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-placeholder-key")
    get_settings.cache_clear()
    settings = get_settings()

    assert settings.is_openai_configured is True
