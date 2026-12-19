"""SQLAlchemy ORM models for Multi-Round Company Hiring Simulation."""

import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HiringDriveRecord(Base):
    """Stores a multi-round company hiring simulation workflow per candidate."""

    __tablename__ = "hiring_drives"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    candidate_session_id: Mapped[str] = mapped_column(
        String(128), nullable=False, index=True
    )
    resume_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    jd_analysis_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("job_description_analyses.id", ondelete="SET NULL"), nullable=True
    )
    company_name: Mapped[str] = mapped_column(String(200), nullable=False, default="Target Tech Co.")
    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    communication_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    difficulty: Mapped[str] = mapped_column(String(32), nullable=False, default="Adaptive")
    feedback_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="simulation")
    enable_followups: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="CREATED", index=True)
    current_round_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    overall_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hiring_decision: Mapped[str] = mapped_column(String(32), nullable=False, default="Pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    rounds: Mapped[list["HiringRoundRecord"]] = relationship(
        "HiringRoundRecord",
        back_populates="drive",
        cascade="all, delete-orphan",
        order_by="HiringRoundRecord.round_number",
    )


class HiringRoundRecord(Base):
    """Stores an individual round inside a multi-round hiring simulation."""

    __tablename__ = "hiring_rounds"
    __table_args__ = (
        UniqueConstraint("drive_id", "round_number", name="uq_hiring_drive_round_num"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    drive_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("hiring_drives.id", ondelete="CASCADE"), nullable=False, index=True
    )
    candidate_session_id: Mapped[str] = mapped_column(
        String(128), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    round_name: Mapped[str] = mapped_column(String(120), nullable=False)
    round_category: Mapped[str] = mapped_column(String(64), nullable=False)
    round_focus: Mapped[str] = mapped_column(String(255), nullable=False)
    communication_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="text")
    question_count: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    duration_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    question_set_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("question_sets.id", ondelete="SET NULL"), nullable=True
    )
    interview_session_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("interview_sessions.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="LOCKED")
    round_score: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    round_passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    drive: Mapped[HiringDriveRecord] = relationship("HiringDriveRecord", back_populates="rounds")
