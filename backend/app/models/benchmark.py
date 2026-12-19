"""SQLAlchemy ORM model for Real-World Interview Simulation & Benchmarking (Phase 15)."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


class SimulationBenchmarkRecord(Base):
    """Stores reproducible internal practice benchmark evaluations linked to an interview session."""

    __tablename__ = "simulation_benchmarks"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    session_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("interview_sessions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    candidate_session_id: Mapped[Optional[str]] = mapped_column(
        String(128),
        nullable=True,
        index=True,
    )

    benchmark_profile: Mapped[str] = mapped_column(String(100), nullable=False)
    target_level: Mapped[str] = mapped_column(String(32), nullable=False, default="Internship")
    simulation_type: Mapped[str] = mapped_column(String(64), nullable=False)
    benchmark_version: Mapped[str] = mapped_column(String(32), nullable=False, default="15.0")

    overall_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    benchmark_band: Mapped[str] = mapped_column(String(32), nullable=False)
    evaluated_answers_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluation_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)

    dimension_comparisons: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    report_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)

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
