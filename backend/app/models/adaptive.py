"""SQLAlchemy ORM models for the Adaptive Difficulty Engine (Phase 7)."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


class AdaptiveDifficultyStateRecord(Base):
    """Stores the current adaptive difficulty level per (session_id, category_key)."""

    __tablename__ = "adaptive_difficulty_states"
    __table_args__ = (
        UniqueConstraint("session_id", "category_key", name="uq_adaptive_state_session_category"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    current_difficulty: Mapped[str] = mapped_column(String(16), nullable=False, default="Medium")
    last_average_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evaluations_considered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    performance_trend: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="insufficient_data",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class AdaptiveDecisionRecord(Base):
    """Auditable history of every adaptive difficulty decision made during a session."""

    __tablename__ = "adaptive_difficulty_decisions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category_key: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    previous_difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    new_difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    difficulty_changed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    average_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    evaluations_considered: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    performance_trend: Mapped[str] = mapped_column(String(24), nullable=False)
    decision_reason: Mapped[str] = mapped_column(Text, nullable=False)
    selected_question_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("generated_questions.id", ondelete="SET NULL"),
        nullable=True,
    )
    source_strategy: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="none",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
