"""Adaptive Difficulty Engine (Phase 7).

Deterministic, category-wise difficulty adjustment based on reliable Phase 6
evaluations. Never invokes an LLM for threshold calculations.
"""

import uuid
from typing import Optional

from openai import OpenAI
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import DatabaseConnectionError, MockSarthiError
from backend.app.core.logging import get_logger
from backend.app.models.adaptive import (
    AdaptiveDecisionRecord,
    AdaptiveDifficultyStateRecord,
)
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.schemas.adaptive import (
    AdaptiveDecisionResponse,
    AdaptiveStatusResponse,
    CategoryDifficultyStateResponse,
    DifficultyTier,
    PerformanceTrend,
    PerformanceTrendResponse,
)
from backend.app.services.interview.question_sequencer import (
    get_answered_question_ids,
    get_ordered_questions,
)
from backend.app.services.question_service import generate_single_question_for_set

logger = get_logger("services.adaptive")

DIFFICULTY_ORDER: list[DifficultyTier] = ["Easy", "Medium", "Hard"]
CONFIDENCE_RANK: dict[str, int] = {"low": 1, "medium": 2, "high": 3}

CANONICAL_CATEGORY_MAP: dict[str, str] = {
    "python": "Python",
    "sql": "SQL",
    "postgresql": "SQL",
    "mysql": "SQL",
    "dbms": "DBMS",
    "database": "DBMS",
    "databases": "DBMS",
    "dsa": "DSA",
    "data structures": "DSA",
    "algorithms": "DSA",
    "oop": "OOP",
    "genai": "GenAI",
    "llm": "GenAI",
    "openai": "GenAI",
    "backend": "Backend",
    "fastapi": "Backend",
    "api": "Backend",
    "rest api": "Backend",
    "project-based": "Project-Based",
    "hr": "HR",
    "behavioral": "Behavioral",
    "problem-solving": "Problem-Solving",
    "scenario-based": "Scenario-Based",
    "coding": "Coding",
}


def _normalize_difficulty(level: Optional[str], fallback: DifficultyTier = "Medium") -> DifficultyTier:
    if level in DIFFICULTY_ORDER:
        return level  # type: ignore[return-value]
    return fallback


def resolve_category_key(question: GeneratedQuestionRecord) -> str:
    """Resolve an independent category key so Python and SQL adapt separately."""
    for candidate in (question.related_skill, question.subcategory, question.category):
        if not candidate:
            continue
        cleaned = candidate.strip()
        lower = cleaned.lower()
        if lower in CANONICAL_CATEGORY_MAP:
            return CANONICAL_CATEGORY_MAP[lower]
        for token, canonical in CANONICAL_CATEGORY_MAP.items():
            if token in lower:
                return canonical
    return (question.subcategory or question.category or "General").strip()


def _step_up(current: DifficultyTier) -> DifficultyTier:
    idx = DIFFICULTY_ORDER.index(current)
    return DIFFICULTY_ORDER[min(idx + 1, len(DIFFICULTY_ORDER) - 1)]


def _step_down(current: DifficultyTier) -> DifficultyTier:
    idx = DIFFICULTY_ORDER.index(current)
    return DIFFICULTY_ORDER[max(idx - 1, 0)]


def analyze_performance_trend(scores: list[float]) -> PerformanceTrend:
    """Classify the recent score trajectory deterministically."""
    if len(scores) < 2:
        return "insufficient_data"

    spread = max(scores) - min(scores)
    deltas = [scores[i] - scores[i - 1] for i in range(1, len(scores))]

    if spread <= 12.0:
        return "stable"
    if all(d >= -3.0 for d in deltas) and (scores[-1] - scores[0]) >= 8.0:
        return "improving"
    if all(d <= 3.0 for d in deltas) and (scores[0] - scores[-1]) >= 8.0:
        return "declining"
    return "mixed"


def decide_next_difficulty(
    current_difficulty: DifficultyTier,
    category: str,
    scores: list[float],
    settings: Settings,
) -> tuple[DifficultyTier, bool, Optional[float], PerformanceTrend, str]:
    """Apply deterministic, trend-aware step-wise rules to determine the next difficulty.

    Returns (new_difficulty, changed, average_score, trend, decision_reason).
    """
    current = _normalize_difficulty(current_difficulty)
    count = len(scores)
    if count == 0:
        return (
            current,
            False,
            None,
            "insufficient_data",
            f"Not enough reliable {category} evaluations yet. Continuing at {current} difficulty.",
        )

    avg = round(sum(scores) / count, 2)
    trend = analyze_performance_trend(scores)

    if count < settings.adaptive_min_evaluations:
        return (
            current,
            False,
            avg,
            "insufficient_data",
            f"Gathering more evidence on {category} ({count}/{settings.adaptive_min_evaluations} "
            f"reliable answers). Maintaining {current} difficulty for now.",
        )

    inc_thresh = settings.adaptive_increase_threshold
    dec_thresh = settings.adaptive_decrease_threshold

    # Strong consistency check: avoid jumping on a single outlier spike.
    consistent_high = sum(1 for s in scores if s >= (inc_thresh - 10.0)) >= 2
    consistent_low = sum(1 for s in scores if s < (dec_thresh + 10.0)) >= 2

    if avg >= inc_thresh and consistent_high and trend not in {"declining", "mixed"}:
        target = _step_up(current)
        if target != current:
            return (
                target,
                True,
                avg,
                trend,
                f"Your recent {category} answers have been consistently strong (avg {avg:.1f}). "
                f"Moving up from {current} to {target} difficulty.",
            )
        return (
            current,
            False,
            avg,
            trend,
            f"Your recent {category} performance is consistently strong (avg {avg:.1f}) "
            f"at the highest level ({current}). Continuing at {current}.",
        )

    if avg < dec_thresh and consistent_low and trend != "improving":
        target = _step_down(current)
        if target != current:
            return (
                target,
                True,
                avg,
                trend,
                f"Your recent {category} performance (avg {avg:.1f}) suggests practicing at a "
                f"more foundational level. Adjusting from {current} to {target} difficulty.",
            )
        return (
            current,
            False,
            avg,
            trend,
            f"Your recent {category} answers (avg {avg:.1f}) show room to strengthen fundamentals. "
            f"Staying at {current} difficulty for more practice.",
        )

    return (
        current,
        False,
        avg,
        trend,
        f"Your recent {category} performance (avg {avg:.1f}, trend: {trend}) indicates that "
        f"continuing at {current} difficulty is the best fit right now.",
    )


def get_reliable_category_evaluations(
    db: Session,
    session_id: str,
    category_key: str,
    settings: Settings,
) -> list[AnswerEvaluationRecord]:
    """Return latest reliable completed evaluations strictly for (session_id, category_key).

    Excludes failed, pending, missing-score, and below-threshold confidence evaluations.
    """
    min_rank = CONFIDENCE_RANK.get(settings.adaptive_min_confidence.lower(), 2)
    stmt = (
        select(AnswerEvaluationRecord, GeneratedQuestionRecord)
        .join(
            GeneratedQuestionRecord,
            AnswerEvaluationRecord.question_id == GeneratedQuestionRecord.id,
        )
        .where(
            AnswerEvaluationRecord.session_id == session_id,
            AnswerEvaluationRecord.evaluation_status == "completed",
            AnswerEvaluationRecord.overall_score.is_not(None),
        )
        .order_by(desc(AnswerEvaluationRecord.created_at))
    )

    rows = db.execute(stmt).all()
    matched: list[AnswerEvaluationRecord] = []
    for eval_rec, q_rec in rows:
        conf_rank = CONFIDENCE_RANK.get((eval_rec.evaluation_confidence or "").lower(), 0)
        if conf_rank < min_rank:
            continue
        if resolve_category_key(q_rec) != category_key:
            continue
        matched.append(eval_rec)
        if len(matched) >= settings.adaptive_window_size:
            break

    # Return chronological order (oldest -> newest) for trend analysis.
    matched.reverse()
    return matched


def _get_or_create_category_state(
    db: Session,
    session_id: str,
    category_key: str,
    initial_difficulty: DifficultyTier,
) -> AdaptiveDifficultyStateRecord:
    stmt = select(AdaptiveDifficultyStateRecord).where(
        AdaptiveDifficultyStateRecord.session_id == session_id,
        AdaptiveDifficultyStateRecord.category_key == category_key,
    )
    state = db.execute(stmt).scalar_one_or_none()
    if state is None:
        state = AdaptiveDifficultyStateRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            category_key=category_key,
            current_difficulty=initial_difficulty,
            evaluations_considered=0,
            performance_trend="insufficient_data",
        )
        db.add(state)
        db.flush()
    return state


def _to_decision_response(record: AdaptiveDecisionRecord) -> AdaptiveDecisionResponse:
    return AdaptiveDecisionResponse(
        id=record.id,
        session_id=record.session_id,
        category=record.category_key,
        previous_difficulty=_normalize_difficulty(record.previous_difficulty),
        new_difficulty=_normalize_difficulty(record.new_difficulty),
        difficulty_changed=record.difficulty_changed,
        evaluations_considered=record.evaluations_considered,
        recent_average_score=record.average_score,
        performance_trend=record.performance_trend,  # type: ignore[arg-type]
        decision_reason=record.decision_reason,
        selected_question_id=record.selected_question_id,
        source_strategy=record.source_strategy,
        created_at=record.created_at,
    )


def evaluate_and_select_next_question(
    db: Session,
    session_record: InterviewSessionRecord,
    last_question: GeneratedQuestionRecord,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> tuple[Optional[GeneratedQuestionRecord], Optional[AdaptiveDecisionResponse]]:
    """Run adaptive logic (ONLY for Adaptive sessions) and select/generate next question.

    Returns (next_question, adaptive_decision).
    For fixed difficulty sessions (Easy, Medium, Hard), returns (None, None) immediately.
    """
    if session_record.difficulty != "Adaptive":
        return None, None

    category_key = resolve_category_key(last_question)
    initial_diff = _normalize_difficulty(settings.adaptive_initial_difficulty, "Medium")
    state = _get_or_create_category_state(db, session_record.id, category_key, initial_diff)
    previous_diff = _normalize_difficulty(state.current_difficulty, initial_diff)

    reliable_evals = get_reliable_category_evaluations(
        db=db,
        session_id=session_record.id,
        category_key=category_key,
        settings=settings,
    )
    scores = [float(ev.overall_score) for ev in reliable_evals if ev.overall_score is not None]

    new_diff, changed, avg_score, trend, reason = decide_next_difficulty(
        current_difficulty=previous_diff,
        category=category_key,
        scores=scores,
        settings=settings,
    )

    answered_ids = get_answered_question_ids(db, session_record.id)
    ordered = get_ordered_questions(db, session_record.question_set_id)
    unanswered = [q for q in ordered if q.id not in answered_ids]

    selected_question: Optional[GeneratedQuestionRecord] = None
    source_strategy = "none"

    # Only select/generate another question if the interview still has remaining slots.
    if len(answered_ids) < session_record.total_questions:
        # 1. Prefer an unused question matching BOTH target difficulty and category key.
        for q in unanswered:
            if q.difficulty == new_diff and resolve_category_key(q) == category_key:
                selected_question = q
                source_strategy = "reused_from_set"
                break

        # 2. Otherwise reuse any unused question at the target difficulty in the set.
        if selected_question is None:
            for q in unanswered:
                if q.difficulty == new_diff:
                    selected_question = q
                    source_strategy = "reused_from_set"
                    break

        # 3. If unavailable, request a new question at target difficulty from Phase 4.
        if selected_question is None and settings.adaptive_allow_dynamic_generation:
            try:
                existing_texts = [q.question_text for q in ordered]
                selected_question = generate_single_question_for_set(
                    db=db,
                    settings=settings,
                    question_set_id=session_record.question_set_id,
                    target_difficulty=new_diff,
                    focus_category=category_key,
                    existing_question_texts=existing_texts,
                    openai_client=openai_client,
                )
                source_strategy = "generated_phase4"
            except MockSarthiError as exc:
                logger.warning(
                    "Dynamic Phase 4 question generation failed (%s); falling back to next unused question.",
                    exc.message,
                )

        # 4. Safe fallback to next unanswered question in existing set (never fake questions).
        if selected_question is None and unanswered:
            selected_question = unanswered[0]
            source_strategy = "reused_from_set"

    state.current_difficulty = new_diff
    state.last_average_score = avg_score
    state.evaluations_considered = len(scores)
    state.performance_trend = trend

    decision = AdaptiveDecisionRecord(
        id=str(uuid.uuid4()),
        session_id=session_record.id,
        category_key=category_key,
        previous_difficulty=previous_diff,
        new_difficulty=new_diff,
        difficulty_changed=changed,
        average_score=avg_score,
        evaluations_considered=len(scores),
        performance_trend=trend,
        decision_reason=reason,
        selected_question_id=selected_question.id if selected_question else None,
        source_strategy=source_strategy,
    )

    try:
        db.add(decision)
        db.commit()
        db.refresh(decision)
        db.refresh(state)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving adaptive decision: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to persist adaptive difficulty decision.") from exc

    logger.info(
        "Adaptive decision session=%s category=%s %s->%s (avg=%s, n=%d, trend=%s, source=%s)",
        session_record.id,
        category_key,
        previous_diff,
        new_diff,
        avg_score,
        len(scores),
        trend,
        source_strategy,
    )
    return selected_question, _to_decision_response(decision)


def get_adaptive_status(
    db: Session,
    session_id: str,
    settings: Settings,
) -> AdaptiveStatusResponse:
    """Return overall adaptive status and per-category difficulties for a session."""
    session_record = db.get(InterviewSessionRecord, session_id)
    if session_record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    adaptive_enabled = session_record.difficulty == "Adaptive"
    if not adaptive_enabled:
        fixed_diff = _normalize_difficulty(session_record.difficulty, "Medium")
        return AdaptiveStatusResponse(
            session_id=session_record.id,
            session_difficulty_mode=session_record.difficulty,
            adaptive_enabled=False,
            current_difficulty=fixed_diff,
            category_states=[],
        )

    cat_states = get_category_difficulties(db, session_id)
    current = (
        cat_states[0].current_difficulty
        if cat_states
        else _normalize_difficulty(settings.adaptive_initial_difficulty, "Medium")
    )
    return AdaptiveStatusResponse(
        session_id=session_record.id,
        session_difficulty_mode=session_record.difficulty,
        adaptive_enabled=True,
        current_difficulty=current,
        category_states=cat_states,
    )


def get_category_difficulties(
    db: Session,
    session_id: str,
) -> list[CategoryDifficultyStateResponse]:
    """Return category-wise adaptive difficulty states strictly for one session."""
    session_record = db.get(InterviewSessionRecord, session_id)
    if session_record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    stmt = (
        select(AdaptiveDifficultyStateRecord)
        .where(AdaptiveDifficultyStateRecord.session_id == session_id)
        .order_by(desc(AdaptiveDifficultyStateRecord.updated_at))
    )
    states = db.execute(stmt).scalars().all()
    return [
        CategoryDifficultyStateResponse(
            category=s.category_key,
            current_difficulty=_normalize_difficulty(s.current_difficulty),
            last_average_score=s.last_average_score,
            evaluations_considered=s.evaluations_considered,
            performance_trend=s.performance_trend,  # type: ignore[arg-type]
            updated_at=s.updated_at,
        )
        for s in states
    ]


def get_decision_history(
    db: Session,
    session_id: str,
    category: Optional[str] = None,
) -> list[AdaptiveDecisionResponse]:
    """Return chronological adaptive decision audit history for one session."""
    session_record = db.get(InterviewSessionRecord, session_id)
    if session_record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    stmt = (
        select(AdaptiveDecisionRecord)
        .where(AdaptiveDecisionRecord.session_id == session_id)
        .order_by(AdaptiveDecisionRecord.created_at)
    )
    if category:
        stmt = stmt.where(AdaptiveDecisionRecord.category_key == category)
    records = db.execute(stmt).scalars().all()
    return [_to_decision_response(r) for r in records]


def get_performance_trend(
    db: Session,
    session_id: str,
    category: str,
    settings: Settings,
) -> PerformanceTrendResponse:
    """Return the recent reliable evaluation scores and trend for a session category."""
    session_record = db.get(InterviewSessionRecord, session_id)
    if session_record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    reliable_evals = get_reliable_category_evaluations(
        db=db,
        session_id=session_id,
        category_key=category,
        settings=settings,
    )
    scores = [float(ev.overall_score) for ev in reliable_evals if ev.overall_score is not None]
    avg = round(sum(scores) / len(scores), 2) if scores else None
    trend = analyze_performance_trend(scores)
    return PerformanceTrendResponse(
        session_id=session_id,
        category=category,
        evaluations_considered=len(scores),
        recent_scores=scores,
        average_score=avg,
        performance_trend=trend,
    )
