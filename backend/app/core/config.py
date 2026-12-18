"""Centralized application configuration loaded from environment variables."""

import os
from functools import lru_cache
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Project root: MockSarthi/
PROJECT_ROOT = Path(__file__).resolve().parents[3]
ENV_FILE = PROJECT_ROOT / ".env"


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_csv(value: Optional[str], default: list[str]) -> list[str]:
    if not value:
        return default
    items = [item.strip() for item in value.split(",") if item.strip()]
    return items or default


class Settings(BaseModel):
    """Validated application settings."""

    app_name: str = Field(default="MockSarthi")
    app_env: str = Field(default="development")
    debug: bool = Field(default=True)
    log_level: str = Field(default="INFO")

    backend_host: str = Field(default="127.0.0.1")
    backend_port: int = Field(default=8000)
    backend_url: str = Field(default="http://127.0.0.1:8000")

    frontend_url: str = Field(default="http://localhost:8501")
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8501", "http://127.0.0.1:8501"]
    )

    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_db: str = Field(default="mocksarthi")
    postgres_user: str = Field(default="postgres")
    postgres_password: str = Field(default="")
    database_url_override: Optional[str] = Field(default=None)

    # Prepared for Phase 2+ GenAI integration (unused in Phase 1)
    openai_api_key: Optional[str] = Field(default=None)
    openai_model: str = Field(default="gpt-4o-mini")

    @property
    def database_url(self) -> str:
        """Return the SQLAlchemy PostgreSQL connection URL."""
        if self.database_url_override:
            return self.database_url_override
        user = quote_plus(self.postgres_user)
        password = quote_plus(self.postgres_password)
        return (
            f"postgresql+psycopg://{user}:{password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def masked_database_url(self) -> str:
        """Return database URL with password masked for safe logging."""
        if self.database_url_override:
            return "postgresql+psycopg://***:***@<configured-via-DATABASE_URL>"
        return (
            f"postgresql+psycopg://{self.postgres_user}:***"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def is_openai_configured(self) -> bool:
        """Check whether an OpenAI API key is set (not empty or placeholder)."""
        if not self.openai_api_key:
            return False
        return self.openai_api_key.strip() not in {"", "your_openai_api_key_here"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load environment variables from .env (if present) and return cached Settings."""
    load_dotenv(dotenv_path=ENV_FILE, override=False)

    return Settings(
        app_name=os.getenv("APP_NAME", "MockSarthi"),
        app_env=os.getenv("APP_ENV", "development"),
        debug=_parse_bool(os.getenv("DEBUG"), default=True),
        log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        backend_host=os.getenv("BACKEND_HOST", "127.0.0.1"),
        backend_port=int(os.getenv("BACKEND_PORT", "8000")),
        backend_url=os.getenv("BACKEND_URL", "http://127.0.0.1:8000"),
        frontend_url=os.getenv("FRONTEND_URL", "http://localhost:8501"),
        cors_origins=_parse_csv(
            os.getenv("CORS_ORIGINS"),
            default=["http://localhost:8501", "http://127.0.0.1:8501"],
        ),
        postgres_host=os.getenv("POSTGRES_HOST", "localhost"),
        postgres_port=int(os.getenv("POSTGRES_PORT", "5432")),
        postgres_db=os.getenv("POSTGRES_DB", "mocksarthi"),
        postgres_user=os.getenv("POSTGRES_USER", "postgres"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", ""),
        database_url_override=os.getenv("DATABASE_URL") or None,
        openai_api_key=os.getenv("OPENAI_API_KEY") or None,
        openai_model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
    )
