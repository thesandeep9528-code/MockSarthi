"""SQLAlchemy ORM models for Intelligent Contextual Follow-up Engine (Phase 8)."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import (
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


class FollowUpQuestionRecord(Base):
    """Stores contextual follow-up questions linked to parent question, answer, and session."""

    __tablename__ = "followup_questions"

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
    parent_question_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generated_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_followup_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("followup_questions.id", ondelete="SET NULL"),
        nullable=True,
    )
    related_answer_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("interview_answers.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    followup_type: Mapped[str] = mapped_column(String(32), nullable=False)
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    target_concept: Mapped[str] = mapped_column(String(160), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    followup_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    priority: Mapped[str] = mapped_column(String(16), nullable=False, default="medium")
    estimated_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=3)

    # Internal guidance fields (never exposed in candidate-facing responses)
    generation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    expected_response_focus: Mapped[str] = mapped_column(Text, nullable=False)
    context_evidence: Mapped[str] = mapped_column(Text, nullable=False)

    generation_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="issued",
        index=True,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    model_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class FollowUpAnswerRecord(Base):
    """Stores candidate answers submitted to a contextual follow-up question."""

    __tablename__ = "followup_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "followup_id", name="uq_session_followup_answer"),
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
    followup_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("followup_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_question_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("generated_questions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    answer_content: Mapped[str] = mapped_column(Text, nullable=False)
    submission_status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="submitted",
    )
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
