"""Pydantic schemas for health-check responses."""

from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    """Database connectivity status."""

    connected: bool
    detail: str


class HealthResponse(BaseModel):
    """Overall backend and database health status."""

    status: str
    app_name: str
    environment: str
    database: DatabaseHealth
    openai_configured: bool
