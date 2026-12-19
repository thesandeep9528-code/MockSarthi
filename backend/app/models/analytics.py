"""SQLAlchemy ORM models for Performance Analytics, Readiness & Roadmap (Phase 14)."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Float, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


class AnalyticsSnapshotRecord(Base):
    """Stores reproducible analytics & readiness assessment snapshots per candidate."""

    __tablename__ = "analytics_snapshots"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    candidate_session_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    target_role: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    methodology_version: Mapped[str] = mapped_column(String(32), nullable=False, default="14.0")

    completed_interviews_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluated_answers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    overall_readiness_label: Mapped[str] = mapped_column(String(32), nullable=False)
    overall_readiness_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    readiness_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    weaknesses_payload: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class PreparationRoadmapItemRecord(Base):
    """Stores personalized, prioritized preparation roadmap items and completion status."""

    __tablename__ = "preparation_roadmap_items"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    candidate_session_id: Mapped[str] = mapped_column(
        String(128),
        nullable=False,
        index=True,
    )
    topic_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    skill_or_topic: Mapped[str] = mapped_column(String(200), nullable=False)
    target_role: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)

    why_needed: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_evidence: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")  # high | medium | low
    priority_score: Mapped[float] = mapped_column(Float, nullable=False, default=50.0)

    suggested_activity: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_question_type: Mapped[str] = mapped_column(String(64), nullable=False, default="Technical")
    target_difficulty: Mapped[str] = mapped_column(String(24), nullable=False, default="Medium")
    completion_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="Not Started",
    )  # Not Started | In Progress | Completed

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
