"""SQLAlchemy ORM models for AI Personalization & Continuous Learning (Phase 17)."""

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CandidatePersonalizationProfileRecord(Base):
    """Derived, lightweight personalization snapshot for a candidate session."""

    __tablename__ = "candidate_personalization_profiles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_session_id: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True, index=True
    )
    target_role: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    resume_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    jd_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("job_description_analyses.id", ondelete="SET NULL"), nullable=True
    )
    profile_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    processed_session_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    last_processed_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class PersonalizationMemoryRecord(Base):
    """Persistent, categorized interview memory per candidate (deduplicated by category + topic_key)."""

    __tablename__ = "personalization_memories"
    __table_args__ = (
        UniqueConstraint(
            "candidate_session_id",
            "memory_category",
            "topic_key",
            name="uq_memory_candidate_cat_topic",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    memory_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    topic_key: Mapped[str] = mapped_column(String(160), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    source_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    source_evaluation_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class TopicRetentionRecord(Base):
    """Lightweight knowledge retention and reassessment tracking per topic."""

    __tablename__ = "topic_retention_states"
    __table_args__ = (
        UniqueConstraint(
            "candidate_session_id",
            "topic_key",
            name="uq_retention_candidate_topic",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    topic_key: Mapped[str] = mapped_column(String(160), nullable=False)
    topic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(80), nullable=False)
    retention_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="Not Enough Evidence"
    )
    previous_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    latest_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    last_practiced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )


class PreparationPlanRecord(Base):
    """Daily personalized preparation plan for a candidate."""

    __tablename__ = "preparation_plans"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    candidate_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    daily_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=45)
    preferred_duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=20)
    preparation_focus: Mapped[str] = mapped_column(String(120), nullable=False, default="Balanced")
    target_interview_date: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    total_planned_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    tasks: Mapped[list["PreparationPlanTaskRecord"]] = relationship(
        "PreparationPlanTaskRecord",
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PreparationPlanTaskRecord.priority_rank",
    )


class PreparationPlanTaskRecord(Base):
    """Individual task inside a candidate's daily preparation plan."""

    __tablename__ = "preparation_plan_tasks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("preparation_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_session_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    priority_rank: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    activity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False, default="Medium")
    estimated_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    completion_status: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    plan: Mapped[PreparationPlanRecord] = relationship(
        "PreparationPlanRecord", back_populates="tasks"
    )
