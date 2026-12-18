"""SQLAlchemy ORM model for WebRTC Video Interview Connections (Phase 11)."""

import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


class VideoSessionConnectionRecord(Base):
    """Stores WebRTC connection state, media availability, and latency metadata (never raw video)."""

    __tablename__ = "video_connections"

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

    communication_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="video")
    webrtc_state: Mapped[str] = mapped_column(String(24), nullable=False, default="new", index=True)
    signaling_state: Mapped[str] = mapped_column(String(32), nullable=False, default="stable")
    ice_connection_state: Mapped[str] = mapped_column(String(24), nullable=False, default="new")

    camera_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    camera_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mic_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    mic_muted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    interruption_status: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ice_candidate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reconnect_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    connection_latency_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    connected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    disconnected_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_heartbeat_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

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
