"""SQLAlchemy ORM models for Intelligent Interview Question Generation."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class QuestionSetRecord(Base):
    """Stores a question generation request, configuration, token usage, latency, and status."""

    __tablename__ = "question_sets"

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
    jd_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("job_description_analyses.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False)
    requested_question_count: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False)

    generation_config: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    distribution_rationale: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    generation_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    llm_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    prompt_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    questions: Mapped[list["GeneratedQuestionRecord"]] = relationship(
        back_populates="question_set",
        cascade="all, delete-orphan",
        order_by="GeneratedQuestionRecord.order_index",
    )


class GeneratedQuestionRecord(Base):
    """Stores an individual generated interview question and separated interviewer guidance."""

    __tablename__ = "generated_questions"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    question_set_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("question_sets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)

    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    subcategory: Mapped[str] = mapped_column(String(100), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False)
    question_type: Mapped[str] = mapped_column(String(64), nullable=False)

    related_skill: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    related_concept: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    source_context: Mapped[str] = mapped_column(String(32), nullable=False)
    source_evidence: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    estimated_time_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=5)

    coding_spec: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    # Internal interviewer guidance stored separately from candidate-visible fields.
    interviewer_guidance: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    question_set: Mapped[QuestionSetRecord] = relationship(back_populates="questions")
