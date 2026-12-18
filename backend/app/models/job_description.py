"""SQLAlchemy ORM model for Job Description Intelligence & Resume Matching."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


class JobDescriptionAnalysisRecord(Base):
    """Stores JD metadata, extracted JD profile, hybrid match breakdown, and prep report."""

    __tablename__ = "job_description_analyses"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    resume_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    job_title: Mapped[str] = mapped_column(String(200), nullable=False)
    raw_jd_text: Mapped[str] = mapped_column(Text, nullable=False)
    jd_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    extracted_jd_profile: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    match_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    scoring_breakdown: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    matched_requirements: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    missing_or_weak_requirements: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(
        JSON, nullable=True
    )
    project_relevance: Mapped[Optional[list[dict[str, Any]]]] = mapped_column(JSON, nullable=True)
    experience_alignment: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    education_alignment: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    preparation_report: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)

    processing_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    llm_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    embedding_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
