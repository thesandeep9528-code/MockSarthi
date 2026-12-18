"""SQLAlchemy ORM models for the Shared AI Interview Engine (Phase 5)."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class InterviewSessionRecord(Base):
    """Stores an interview session lifecycle, active position, and metadata."""

    __tablename__ = "interview_sessions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    candidate_session_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )
    question_set_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("question_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    resume_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    jd_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("job_description_analyses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False)
    communication_mode: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="text",
    )

    status: Mapped[str] = mapped_column(
        String(24),
        nullable=False,
        default="CREATED",
        index=True,
    )
    # 0 = not started yet; 1..total_questions = active question order_index
    current_question_position: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=0,
    )
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    # Compatible with future summarization-based memory
    context_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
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

    messages: Mapped[list["InterviewMessageRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InterviewMessageRecord.turn_number",
    )
    answers: Mapped[list["InterviewAnswerRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InterviewAnswerRecord.submitted_at",
    )
    events: Mapped[list["InterviewSessionEventRecord"]] = relationship(
        back_populates="session",
        cascade="all, delete-orphan",
        order_by="InterviewSessionEventRecord.created_at",
    )


class InterviewMessageRecord(Base):
    """Stores ordered conversation messages isolated per interview session."""

    __tablename__ = "interview_messages"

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
    question_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("generated_questions.id", ondelete="SET NULL"),
        nullable=True,
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    turn_number: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    session: Mapped[InterviewSessionRecord] = relationship(back_populates="messages")


class InterviewAnswerRecord(Base):
    """Stores candidate answers linked to the issued question (one answer per question)."""

    __tablename__ = "interview_answers"
    __table_args__ = (
        UniqueConstraint("session_id", "question_id", name="uq_session_question_answer"),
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
    question_id: Mapped[str] = mapped_column(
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

    session: Mapped[InterviewSessionRecord] = relationship(back_populates="answers")


class InterviewSessionEventRecord(Base):
    """Audit log of interview lifecycle and question/answer events."""

    __tablename__ = "interview_session_events"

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
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    question_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    details: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    session: Mapped[InterviewSessionRecord] = relationship(back_populates="events")
