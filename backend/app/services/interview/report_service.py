"""Server-side interview timer, post-interview report, and history comparison service (Phase 9)."""

from collections import defaultdict
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.core.exceptions import MockSarthiError
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.followup import FollowUpAnswerRecord, FollowUpQuestionRecord
from backend.app.models.interview import (
    InterviewAnswerRecord,
    InterviewSessionEventRecord,
    InterviewSessionRecord,
)
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.schemas.evaluation import (
    AnswerEvaluationResponse,
    DimensionScores,
    EvaluationFeedback,
)
from backend.app.schemas.followup import FollowUpCandidateView
from backend.app.schemas.interview import (
    CategoryPerformanceSummary,
    InterviewComparisonItem,
    InterviewComparisonResponse,
    InterviewReportResponse,
    InterviewSessionResponse,
    InterviewTimerResponse,
    QuestionAnswerFeedbackItem,
)
from backend.app.services.adaptive_difficulty_service import resolve_category_key
from backend.app.services.followup_generation_service import to_followup_candidate_view
from backend.app.services.interview.question_sequencer import get_ordered_questions


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def compute_session_timer(
    db: Session,
    session_record: InterviewSessionRecord,
    now: Optional[datetime] = None,
) -> InterviewTimerResponse:
    """Compute server-authoritative elapsed & remaining seconds, subtracting paused intervals."""
    current_time = _ensure_utc(now or datetime.now(timezone.utc))
    total_allowed = max(1, session_record.duration_minutes) * 60

    if session_record.started_at is None:
        return InterviewTimerResponse(
            session_id=session_record.id,
            status=session_record.status,  # type: ignore[arg-type]
            duration_minutes=session_record.duration_minutes,
            elapsed_seconds=0,
            remaining_seconds=total_allowed,
            is_expired=False,
            server_timestamp=current_time,
        )

    start_ts = _ensure_utc(session_record.started_at)
    end_ref = _ensure_utc(session_record.ended_at) if session_record.ended_at else current_time

    stmt = (
        select(InterviewSessionEventRecord)
        .where(
            InterviewSessionEventRecord.session_id == session_record.id,
            InterviewSessionEventRecord.event_type.in_(["INTERVIEW_PAUSED", "INTERVIEW_RESUMED"]),
        )
        .order_by(InterviewSessionEventRecord.created_at)
    )
    events = list(db.execute(stmt).scalars().all())

    paused_seconds = 0.0
    pause_start: Optional[datetime] = None
    for ev in events:
        ev_ts = _ensure_utc(ev.created_at)
        if ev.event_type == "INTERVIEW_PAUSED" and pause_start is None:
            pause_start = ev_ts
        elif ev.event_type == "INTERVIEW_RESUMED" and pause_start is not None:
            paused_seconds += max(0.0, (ev_ts - pause_start).total_seconds())
            pause_start = None

    if pause_start is not None:
        paused_seconds += max(0.0, (end_ref - pause_start).total_seconds())

    raw_elapsed = max(0.0, (end_ref - start_ts).total_seconds() - paused_seconds)
    elapsed_sec = int(raw_elapsed)
    remaining_sec = max(0, total_allowed - elapsed_sec)
    is_expired = (
        session_record.status in {"IN_PROGRESS", "PAUSED"} and remaining_sec == 0
    )

    return InterviewTimerResponse(
        session_id=session_record.id,
        status=session_record.status,  # type: ignore[arg-type]
        duration_minutes=session_record.duration_minutes,
        elapsed_seconds=elapsed_sec,
        remaining_seconds=remaining_sec,
        is_expired=is_expired,
        server_timestamp=current_time,
    )


def get_session_config_flags(
    db: Session,
    session_id: str,
) -> tuple[str, bool]:
    """Read (feedback_mode, enable_followups) from INTERVIEW_CREATED event details."""
    stmt = (
        select(InterviewSessionEventRecord)
        .where(
            InterviewSessionEventRecord.session_id == session_id,
            InterviewSessionEventRecord.event_type == "INTERVIEW_CREATED",
        )
        .limit(1)
    )
    ev = db.execute(stmt).scalar_one_or_none()
    if ev and ev.details:
        feedback_mode = ev.details.get("feedback_mode", "simulation")
        enable_followups = bool(ev.details.get("enable_followups", True))
        return feedback_mode, enable_followups
    return "simulation", True


def get_session_overall_score(db: Session, session_id: str) -> Optional[float]:
    """Compute average score across completed evaluations for a session (or None)."""
    stmt = select(func.avg(AnswerEvaluationRecord.overall_score)).where(
        AnswerEvaluationRecord.session_id == session_id,
        AnswerEvaluationRecord.evaluation_status == "completed",
        AnswerEvaluationRecord.overall_score.is_not(None),
    )
    avg_val = db.execute(stmt).scalar_one_or_none()
    return round(float(avg_val), 2) if avg_val is not None else None


def _to_eval_response(rec: AnswerEvaluationRecord) -> AnswerEvaluationResponse:
    return AnswerEvaluationResponse(
        id=rec.id,
        answer_id=rec.answer_id,
        question_id=rec.question_id,
        session_id=rec.session_id,
        overall_score=rec.overall_score,
        dimension_scores=(
            DimensionScores.model_validate(rec.dimension_scores) if rec.dimension_scores else None
        ),
        weights_used=rec.weights_used,
        feedback=EvaluationFeedback.model_validate(rec.feedback) if rec.feedback else None,
        evaluation_confidence=rec.evaluation_confidence,  # type: ignore[arg-type]
        model_name=rec.model_name,
        prompt_tokens=rec.prompt_tokens,
        completion_tokens=rec.completion_tokens,
        total_tokens=rec.total_tokens,
        latency_ms=rec.latency_ms,
        evaluation_status=rec.evaluation_status,  # type: ignore[arg-type]
        error_message=rec.error_message,
        attempt_count=rec.attempt_count,
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def _dedupe_preserve_order(items: list[str], limit: int = 8) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for item in items:
        cleaned = item.strip()
        if not cleaned:
            continue
        key = cleaned.lower()
        if key not in seen:
            seen.add(key)
            out.append(cleaned)
        if len(out) >= limit:
            break
    return out


def build_interview_report(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> InterviewReportResponse:
    """Build a complete, evidence-grounded post-interview performance report."""
    record = db.get(InterviewSessionRecord, session_id)
    if record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)
    if candidate_session_id and record.candidate_session_id != candidate_session_id:
        raise MockSarthiError("Access denied: session belongs to a different candidate.", status_code=403)

    feedback_mode, enable_followups = get_session_config_flags(db, record.id)
    questions = get_ordered_questions(db, record.question_set_id)

    answers = list(
        db.execute(
            select(InterviewAnswerRecord).where(InterviewAnswerRecord.session_id == record.id)
        )
        .scalars()
        .all()
    )
    answer_by_qid = {a.question_id: a for a in answers}

    evals = list(
        db.execute(
            select(AnswerEvaluationRecord).where(AnswerEvaluationRecord.session_id == record.id)
        )
        .scalars()
        .all()
    )
    eval_by_answer_id = {e.answer_id: e for e in evals}

    followups = list(
        db.execute(
            select(FollowUpQuestionRecord)
            .where(FollowUpQuestionRecord.session_id == record.id)
            .order_by(FollowUpQuestionRecord.created_at)
        )
        .scalars()
        .all()
    )
    followups_by_parent: dict[str, list[FollowUpCandidateView]] = defaultdict(list)
    for f in followups:
        followups_by_parent[f.parent_question_id].append(to_followup_candidate_view(f))

    answered_followup_count = int(
        db.execute(
            select(func.count(FollowUpAnswerRecord.id)).where(
                FollowUpAnswerRecord.session_id == record.id
            )
        ).scalar_one()
    )

    completed_evals = [
        e for e in evals if e.evaluation_status == "completed" and e.overall_score is not None
    ]
    failed_or_pending_count = len(evals) - len(completed_evals)

    overall_score: Optional[float] = None
    dimension_averages: Optional[dict[str, float]] = None
    category_scores: dict[str, list[float]] = defaultdict(list)
    dim_buckets: dict[str, list[float]] = defaultdict(list)
    all_strengths: list[str] = []
    all_mistakes: list[str] = []
    all_missing: list[str] = []
    all_suggestions: list[str] = []

    question_by_id = {q.id: q for q in questions}

    if completed_evals:
        overall_score = round(
            sum(float(e.overall_score) for e in completed_evals) / len(completed_evals),
            2,
        )
        for ev in completed_evals:
            q_rec = question_by_id.get(ev.question_id)
            cat_key = resolve_category_key(q_rec) if q_rec else record.category
            category_scores[cat_key].append(float(ev.overall_score))

            if ev.dimension_scores:
                for dim_key, dim_val in ev.dimension_scores.items():
                    dim_buckets[dim_key].append(float(dim_val))

            if ev.feedback:
                all_strengths.extend(ev.feedback.get("strengths") or [])
                all_mistakes.extend(ev.feedback.get("incorrect_statements") or [])
                all_missing.extend(ev.feedback.get("missing_concepts") or [])
                all_suggestions.extend(ev.feedback.get("improvement_suggestions") or [])

        if dim_buckets:
            dimension_averages = {
                k: round(sum(v) / len(v), 2) for k, v in dim_buckets.items() if v
            }

    category_performance = [
        CategoryPerformanceSummary(
            category=cat,
            evaluated_count=len(scores),
            average_score=round(sum(scores) / len(scores), 2),
        )
        for cat, scores in category_scores.items()
    ]
    category_performance.sort(key=lambda c: c.average_score, reverse=True)

    strongest_areas: list[str] = []
    weakest_areas: list[str] = []
    if dimension_averages:
        sorted_dims = sorted(dimension_averages.items(), key=lambda x: x[1], reverse=True)
        strongest_areas = [
            f"{k.replace('_', ' ').title()} ({v:.1f}/100)" for k, v in sorted_dims[:2] if v >= 60.0
        ]
        weakest_areas = [
            f"{k.replace('_', ' ').title()} ({v:.1f}/100)" for k, v in reversed(sorted_dims[-2:]) if v < 75.0
        ]
    strongest_areas = _dedupe_preserve_order(strongest_areas + all_strengths, limit=5)

    next_steps: list[str] = []
    if not completed_evals:
        next_steps.append(
            "Complete and evaluate at least one interview answer to generate personalized preparation steps."
        )
    else:
        for cat_item in category_performance:
            if cat_item.average_score < 70.0:
                next_steps.append(
                    f"Prioritize reviewing core concepts and mock practice in {cat_item.category} (avg {cat_item.average_score:.1f}/100)."
                )
        for concept in _dedupe_preserve_order(all_missing, limit=3):
            next_steps.append(f"Study and practice explaining: {concept}.")
        if not next_steps:
            next_steps.append(
                "Maintain strong performance by practicing Hard-difficulty and scenario-based questions."
            )

    question_reviews: list[QuestionAnswerFeedbackItem] = []
    for q in questions:
        ans = answer_by_qid.get(q.id)
        ev_rec = eval_by_answer_id.get(ans.id) if ans else None
        question_reviews.append(
            QuestionAnswerFeedbackItem(
                question_id=q.id,
                order_index=q.order_index,
                category=q.category,
                subcategory=q.subcategory,
                difficulty=q.difficulty,
                question_text=q.question_text,
                answer_id=ans.id if ans else None,
                answer_content=ans.answer_content if ans else None,
                evaluation=_to_eval_response(ev_rec) if ev_rec else None,
                followups=followups_by_parent.get(q.id, []),
            )
        )

    session_resp = InterviewSessionResponse(
        id=record.id,
        candidate_session_id=record.candidate_session_id,
        question_set_id=record.question_set_id,
        resume_id=record.resume_id,
        jd_analysis_id=record.jd_analysis_id,
        target_role=record.target_role,
        category=record.category,
        difficulty=record.difficulty,
        communication_mode=record.communication_mode,  # type: ignore[arg-type]
        feedback_mode=feedback_mode,  # type: ignore[arg-type]
        enable_followups=enable_followups,
        status=record.status,  # type: ignore[arg-type]
        current_question_position=record.current_question_position,
        total_questions=record.total_questions,
        duration_minutes=record.duration_minutes,
        total_tokens=record.total_tokens,
        started_at=record.started_at,
        ended_at=record.ended_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
        overall_score=overall_score,
    )

    return InterviewReportResponse(
        session=session_resp,
        overall_score=overall_score,
        has_sufficient_evaluations=len(completed_evals) > 0,
        evaluated_answers_count=len(completed_evals),
        failed_or_pending_evaluations_count=failed_or_pending_count,
        dimension_averages=dimension_averages,
        category_performance=category_performance,
        total_original_questions=len(questions),
        answered_original_questions=len(answers),
        unanswered_original_questions=max(0, len(questions) - len(answers)),
        total_followup_questions=len(followups),
        answered_followup_questions=answered_followup_count,
        strongest_areas=strongest_areas,
        weakest_areas=_dedupe_preserve_order(weakest_areas, limit=4),
        common_mistakes=_dedupe_preserve_order(all_mistakes, limit=6),
        missing_concepts=_dedupe_preserve_order(all_missing, limit=6),
        improvement_recommendations=_dedupe_preserve_order(all_suggestions, limit=6),
        next_preparation_steps=_dedupe_preserve_order(next_steps, limit=5),
        question_reviews=question_reviews,
    )


def compare_interview_sessions(
    db: Session,
    session_ids: list[str],
    candidate_session_id: Optional[str] = None,
) -> InterviewComparisonResponse:
    """Compare multiple historical interview sessions with ownership validation."""
    items: list[InterviewComparisonItem] = []
    scores: list[float] = []

    for sid in session_ids:
        rec = db.get(InterviewSessionRecord, sid)
        if rec is None:
            raise MockSarthiError(f"Interview session '{sid}' not found.", status_code=404)
        if candidate_session_id and rec.candidate_session_id != candidate_session_id:
            raise MockSarthiError("Access denied: session belongs to a different candidate.", status_code=403)

        score = get_session_overall_score(db, rec.id)
        if score is not None:
            scores.append(score)

        ans_count = int(
            db.execute(
                select(func.count(InterviewAnswerRecord.id)).where(
                    InterviewAnswerRecord.session_id == rec.id
                )
            ).scalar_one()
        )
        f_count = int(
            db.execute(
                select(func.count(FollowUpQuestionRecord.id)).where(
                    FollowUpQuestionRecord.session_id == rec.id
                )
            ).scalar_one()
        )

        items.append(
            InterviewComparisonItem(
                session_id=rec.id,
                target_role=rec.target_role,
                category=rec.category,
                difficulty=rec.difficulty,
                status=rec.status,  # type: ignore[arg-type]
                overall_score=score,
                answered_questions=ans_count,
                total_questions=rec.total_questions,
                total_followups=f_count,
                duration_minutes=rec.duration_minutes,
                created_at=rec.created_at,
            )
        )

    avg_across = round(sum(scores) / len(scores), 2) if scores else None
    return InterviewComparisonResponse(
        sessions=items,
        average_score_across_sessions=avg_across,
    )
