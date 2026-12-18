"""Conversation Manager: session-isolated history and bounded LLM context window."""

import uuid
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models.interview import InterviewMessageRecord
from backend.app.schemas.interview import InterviewMessageResponse


def get_next_turn_number(db: Session, session_id: str) -> int:
    """Return the next 1-based turn number for a specific interview session."""
    stmt = select(func.coalesce(func.max(InterviewMessageRecord.turn_number), 0)).where(
        InterviewMessageRecord.session_id == session_id
    )
    current_max = db.execute(stmt).scalar_one()
    return int(current_max) + 1


def append_message(
    db: Session,
    session_id: str,
    role: str,
    content: str,
    question_id: Optional[str] = None,
) -> InterviewMessageRecord:
    """Append an ordered message strictly scoped to `session_id`."""
    turn_number = get_next_turn_number(db, session_id)
    msg = InterviewMessageRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        question_id=question_id,
        role=role,
        content=content,
        turn_number=turn_number,
    )
    db.add(msg)
    db.flush()
    return msg


def get_conversation_history(
    db: Session,
    session_id: str,
) -> list[InterviewMessageResponse]:
    """Return the full ordered conversation history for one session only."""
    stmt = (
        select(InterviewMessageRecord)
        .where(InterviewMessageRecord.session_id == session_id)
        .order_by(InterviewMessageRecord.turn_number)
    )
    records = db.execute(stmt).scalars().all()
    return [
        InterviewMessageResponse(
            id=r.id,
            session_id=r.session_id,
            question_id=r.question_id,
            role=r.role,  # type: ignore[arg-type]
            content=r.content,
            turn_number=r.turn_number,
            created_at=r.created_at,
        )
        for r in records
    ]


def build_bounded_llm_context(
    db: Session,
    session_id: str,
    window_turns: int = 8,
) -> list[dict[str, str]]:
    """Return only the most recent `window_turns` messages to keep LLM context bounded."""
    stmt = (
        select(InterviewMessageRecord)
        .where(InterviewMessageRecord.session_id == session_id)
        .order_by(InterviewMessageRecord.turn_number.desc())
        .limit(window_turns)
    )
    recent_desc = list(db.execute(stmt).scalars().all())
    recent_ordered = list(reversed(recent_desc))
    return [{"role": m.role, "content": m.content} for m in recent_ordered]


def update_rolling_context_summary(
    db: Session,
    session_id: str,
    window_turns: int = 8,
    max_summary_chars: int = 1200,
) -> Optional[str]:
    """Summarize older messages beyond `window_turns` deterministically without extra LLM calls."""
    stmt = (
        select(InterviewMessageRecord)
        .where(InterviewMessageRecord.session_id == session_id)
        .order_by(InterviewMessageRecord.turn_number.asc())
    )
    all_msgs = list(db.execute(stmt).scalars().all())
    if len(all_msgs) <= window_turns:
        return None

    older = all_msgs[:-window_turns]
    snippets: list[str] = []
    for msg in older:
        speaker = "Q" if msg.role == "interviewer" else "A"
        clean = " ".join(msg.content.split())
        if len(clean) > 140:
            clean = clean[:137] + "..."
        snippets.append(f"[{speaker}#{msg.turn_number}] {clean}")

    summary = " | ".join(snippets)
    if len(summary) > max_summary_chars:
        summary = "..." + summary[-(max_summary_chars - 3):]
    return summary
