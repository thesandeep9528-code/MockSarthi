"""SQLAlchemy ORM model for candidate authentication accounts."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database.base import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UserAccountRecord(Base):
    """Stores candidate login credentials mapped to an isolated candidate_session_id."""

    __tablename__ = "user_accounts"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    candidate_session_id: Mapped[str] = mapped_column(
        String(128), nullable=False, unique=True, index=True
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )
