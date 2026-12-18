"""SQLAlchemy ORM models for Real-Time Voice Interview Mode (Phase 10)."""

import uuid
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import (
    JSON,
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


class VoiceTurnRecord(Base):
    """Stores voice turn metadata, STT/TTS status, consent, and delivery metrics (never raw audio bytes)."""

    __tablename__ = "voice_turns"
    __table_args__ = (
        UniqueConstraint("session_id", "idempotency_key", name="uq_voice_turn_session_idempotency"),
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
    question_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    answer_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)
    message_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True, index=True)

    turn_state: Mapped[str] = mapped_column(String(24), nullable=False, default="IDLE")
    communication_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="voice")

    audio_consent_granted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    audio_retained: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    audio_storage_ref: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    audio_format: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    audio_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    audio_duration_seconds: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    language_preference: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    detected_language: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    transcript_raw: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_final: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcription_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    stt_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    stt_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    tts_status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    tts_model: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    tts_voice: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    tts_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    delivery_metrics: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON, nullable=True)
    error_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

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
