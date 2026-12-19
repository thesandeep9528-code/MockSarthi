"""Deterministic Performance Analytics & Historical Progress Engine (Phase 14)."""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Optional

from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.interview import InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.models.voice import VoiceTurnRecord
from backend.app.schemas.analytics import (
    CategoryAnalyticsItem,
    CodingPerformanceSummary,
    DifficultyAnalyticsItem,
    FairSessionComparisonResponse,
    SessionTrendPoint,
    TechnicalDimensionsSummary,
    TrendDirection,
    VoiceDeliverySummary,
)


@dataclass
class ReliableEvalSample:
    """Single deduplicated, reliable evaluation joined with its session and question."""

    evaluation: AnswerEvaluationRecord
    session: InterviewSessionRecord
    question: Optional[GeneratedQuestionRecord]
    category: str
    subcategory: str
    difficulty: str


@dataclass
class CandidateEvaluationDataset:
    """Isolated, clean evaluation dataset for one candidate_session_id."""

    sessions: list[InterviewSessionRecord]
    completed_sessions: list[InterviewSessionRecord]
    reliable_samples: list[ReliableEvalSample]
    excluded_failed_count: int
    excluded_low_confidence_count: int


def load_candidate_dataset(
    db: Session,
    candidate_session_id: str,
    target_role: Optional[str] = None,
) -> CandidateEvaluationDataset:
    """Load strictly isolated, deduplicated, reliable Phase 6 evaluations for a candidate."""
    sess_stmt = (
        select(InterviewSessionRecord)
        .where(InterviewSessionRecord.candidate_session_id == candidate_session_id)
        .order_by(asc(InterviewSessionRecord.created_at))
    )
    if target_role:
        sess_stmt = sess_stmt.where(InterviewSessionRecord.target_role == target_role)
    sessions = list(db.execute(sess_stmt).scalars().all())

    if not sessions:
        return CandidateEvaluationDataset(
            sessions=[],
            completed_sessions=[],
            reliable_samples=[],
            excluded_failed_count=0,
            excluded_low_confidence_count=0,
        )

    sess_map = {s.id: s for s in sessions}
    completed_sessions = [s for s in sessions if s.status == "COMPLETED"]
    session_ids = list(sess_map.keys())

    eval_rows = list(
        db.execute(
            select(AnswerEvaluationRecord)
            .where(AnswerEvaluationRecord.session_id.in_(session_ids))
            .order_by(asc(AnswerEvaluationRecord.created_at))
        ).scalars().all()
    )

    q_ids = {ev.question_id for ev in eval_rows if ev.question_id}
    q_map: dict[str, GeneratedQuestionRecord] = {}
    if q_ids:
        q_rows = db.execute(
            select(GeneratedQuestionRecord).where(GeneratedQuestionRecord.id.in_(list(q_ids)))
        ).scalars().all()
        q_map = {q.id: q for q in q_rows}

    seen_answer_ids: set[str] = set()
    reliable: list[ReliableEvalSample] = []
    excluded_failed = 0
    excluded_low_conf = 0

    for ev in eval_rows:
        if ev.answer_id in seen_answer_ids:
            continue
        seen_answer_ids.add(ev.answer_id)

        if ev.evaluation_status != "completed" or ev.overall_score is None:
            excluded_failed += 1
            continue
        if (ev.evaluation_confidence or "").lower() == "low":
            excluded_low_conf += 1
            continue

        sess = sess_map[ev.session_id]
        q = q_map.get(ev.question_id)
        cat = q.category if q else sess.category
        subcat = q.subcategory if q else sess.category
        diff = q.difficulty if q else sess.difficulty
        reliable.append(
            ReliableEvalSample(
                evaluation=ev,
                session=sess,
                question=q,
                category=cat,
                subcategory=subcat,
                difficulty=diff,
            )
        )

    return CandidateEvaluationDataset(
        sessions=sessions,
        completed_sessions=completed_sessions,
        reliable_samples=reliable,
        excluded_failed_count=excluded_failed,
        excluded_low_confidence_count=excluded_low_conf,
    )


def _avg(values: list[float]) -> Optional[float]:
    return round(sum(values) / len(values), 2) if values else None


def compute_technical_dimensions(samples: list[ReliableEvalSample]) -> TechnicalDimensionsSummary:
    buckets: dict[str, list[float]] = defaultdict(list)
    for s in samples:
        dims = s.evaluation.dimension_scores or {}
        for key in [
            "technical_accuracy",
            "conceptual_understanding",
            "problem_solving_and_reasoning",
            "completeness",
            "communication_clarity",
        ]:
            val = dims.get(key)
            if isinstance(val, (int, float)):
                buckets[key].append(float(val))
    return TechnicalDimensionsSummary(
        technical_accuracy=_avg(buckets["technical_accuracy"]),
        conceptual_understanding=_avg(buckets["conceptual_understanding"]),
        problem_solving_and_reasoning=_avg(buckets["problem_solving_and_reasoning"]),
        completeness=_avg(buckets["completeness"]),
        communication_clarity=_avg(buckets["communication_clarity"]),
    )


def compute_coding_performance(samples: list[ReliableEvalSample]) -> CodingPerformanceSummary:
    coding_samples = [
        s for s in samples
        if s.category == "Coding" or (isinstance(s.evaluation.feedback, dict) and s.evaluation.feedback.get("coding_details"))
    ]
    if not coding_samples:
        return CodingPerformanceSummary(available=False, evaluated_coding_answers=0)

    scores: list[float] = []
    logic_notes: list[str] = []
    edge_notes: list[str] = []
    time_notes: list[str] = []
    space_notes: list[str] = []
    opt_notes: list[str] = []

    for s in coding_samples:
        if s.evaluation.overall_score is not None:
            scores.append(float(s.evaluation.overall_score))
        fb = s.evaluation.feedback or {}
        cd = fb.get("coding_details") or {}
        if cd.get("logic_correctness"):
            logic_notes.append(str(cd["logic_correctness"]))
        if cd.get("edge_case_handling"):
            edge_notes.append(str(cd["edge_case_handling"]))
        if cd.get("time_complexity"):
            time_notes.append(str(cd["time_complexity"]))
        if cd.get("space_complexity"):
            space_notes.append(str(cd["space_complexity"]))
        for opp in cd.get("optimization_opportunities") or []:
            if str(opp) not in opt_notes:
                opt_notes.append(str(opp))

    return CodingPerformanceSummary(
        available=True,
        evaluated_coding_answers=len(coding_samples),
        average_overall_score=_avg(scores),
        logic_correctness_summary=logic_notes[:5],
        edge_case_handling_summary=edge_notes[:5],
        time_complexity_notes=time_notes[:5],
        space_complexity_notes=space_notes[:5],
        optimization_opportunities=opt_notes[:6],
    )


def compute_voice_delivery_summary(
    db: Session,
    sessions: list[InterviewSessionRecord],
) -> VoiceDeliverySummary:
    """Compute voice delivery metrics strictly from Phase 10 VoiceTurnRecord rows."""
    if not sessions:
        return VoiceDeliverySummary(available=False, voice_turns_count=0)

    session_ids = [s.id for s in sessions]
    vt_rows = list(
        db.execute(
            select(VoiceTurnRecord).where(
                VoiceTurnRecord.session_id.in_(session_ids),
                VoiceTurnRecord.transcription_status == "completed",
            )
        ).scalars().all()
    )
    if not vt_rows:
        return VoiceDeliverySummary(available=False, voice_turns_count=0)

    wpms: list[float] = []
    filler_rates: list[float] = []
    pauses_total = 0
    has_pauses = False

    for vt in vt_rows:
        dm = vt.delivery_metrics or {}
        if isinstance(dm.get("speaking_pace_wpm"), (int, float)):
            wpms.append(float(dm["speaking_pace_wpm"]))
        if isinstance(dm.get("filler_word_rate_per_min"), (int, float)):
            filler_rates.append(float(dm["filler_word_rate_per_min"]))
        if isinstance(dm.get("long_pause_count"), int):
            pauses_total += int(dm["long_pause_count"])
            has_pauses = True

    if not wpms and not filler_rates and not has_pauses:
        return VoiceDeliverySummary(available=False, voice_turns_count=len(vt_rows))

    return VoiceDeliverySummary(
        available=True,
        voice_turns_count=len(vt_rows),
        average_speaking_pace_wpm=_avg(wpms),
        average_filler_words_per_min=_avg(filler_rates),
        total_long_pauses=pauses_total if has_pauses else None,
    )


def compute_category_analytics(
    samples: list[ReliableEvalSample],
    settings: Settings,
    include_insufficient: bool = False,
) -> list[CategoryAnalyticsItem]:
    by_cat: dict[str, list[ReliableEvalSample]] = defaultdict(list)
    for s in samples:
        by_cat[s.category].append(s)

    items: list[CategoryAnalyticsItem] = []
    for cat, rows in sorted(by_cat.items()):
        sufficient = len(rows) >= settings.analytics_min_answers_per_category
        if not sufficient and not include_insufficient:
            continue
        scores = [float(r.evaluation.overall_score) for r in rows if r.evaluation.overall_score is not None]
        if not scores:
            continue
        sub_buckets: dict[str, list[float]] = defaultdict(list)
        for r in rows:
            if r.evaluation.overall_score is not None:
                sub_buckets[r.subcategory].append(float(r.evaluation.overall_score))
        sub_avgs = {k: round(sum(v) / len(v), 2) for k, v in sub_buckets.items() if v}

        items.append(
            CategoryAnalyticsItem(
                category=cat,
                subcategory_breakdown=sub_avgs,
                evaluated_answers=len(scores),
                average_score=round(sum(scores) / len(scores), 2),
                min_score=round(min(scores), 2),
                max_score=round(max(scores), 2),
                sufficient_evidence=sufficient,
            )
        )
    return items


def compute_difficulty_breakdown(samples: list[ReliableEvalSample]) -> list[DifficultyAnalyticsItem]:
    by_diff: dict[str, list[float]] = defaultdict(list)
    for s in samples:
        if s.evaluation.overall_score is not None:
            by_diff[s.difficulty].append(float(s.evaluation.overall_score))

    order = {"Easy": 0, "Medium": 1, "Hard": 2}
    items = [
        DifficultyAnalyticsItem(
            difficulty=diff,
            evaluated_answers=len(vals),
            average_score=round(sum(vals) / len(vals), 2),
        )
        for diff, vals in by_diff.items()
    ]
    items.sort(key=lambda x: order.get(x.difficulty, 99))
    return items


def compute_session_trends(dataset: CandidateEvaluationDataset) -> list[SessionTrendPoint]:
    by_sess: dict[str, list[ReliableEvalSample]] = defaultdict(list)
    for s in dataset.reliable_samples:
        by_sess[s.session.id].append(s)

    points: list[SessionTrendPoint] = []
    for sess in dataset.sessions:
        rows = by_sess.get(sess.id, [])
        scores = [float(r.evaluation.overall_score) for r in rows if r.evaluation.overall_score is not None]
        dims = compute_technical_dimensions(rows)
        cov = round((len(rows) / max(1, sess.total_questions)) * 100.0, 1)
        points.append(
            SessionTrendPoint(
                session_id=sess.id,
                target_role=sess.target_role,
                category=sess.category,
                difficulty=sess.difficulty,
                communication_mode=sess.communication_mode,
                status=sess.status,
                created_at=sess.created_at,
                evaluated_answers=len(rows),
                total_questions=sess.total_questions,
                evaluation_coverage_pct=cov,
                overall_score=_avg(scores),
                technical_accuracy=dims.technical_accuracy,
                problem_solving=dims.problem_solving_and_reasoning,
                communication_clarity=dims.communication_clarity,
            )
        )
    return points


def compute_score_trend(points: list[SessionTrendPoint]) -> tuple[TrendDirection, Optional[float]]:
    scored = [p.overall_score for p in points if p.status == "COMPLETED" and p.overall_score is not None]
    if len(scored) < 2:
        return "insufficient_data", None

    delta = round(scored[-1] - scored[0], 2)
    if delta >= 4.0:
        return "improving", delta
    if delta <= -4.0:
        return "worsening", delta
    return "stable", delta


def compare_two_sessions_fairly(
    db: Session,
    candidate_session_id: str,
    session_a_id: str,
    session_b_id: str,
) -> FairSessionComparisonResponse:
    dataset = load_candidate_dataset(db, candidate_session_id)
    points = {p.session_id: p for p in compute_session_trends(dataset)}
    if session_a_id not in points or session_b_id not in points:
        raise MockSarthiError("One or both interview sessions were not found for this candidate.", status_code=404)

    pa = points[session_a_id]
    pb = points[session_b_id]
    warnings: list[str] = []
    if pa.category != pb.category:
        warnings.append(f"Different categories ({pa.category} vs {pb.category}); direct score comparison may be skewed.")
    if pa.difficulty != pb.difficulty:
        warnings.append(f"Different difficulty levels ({pa.difficulty} vs {pb.difficulty}).")
    if pa.total_questions != pb.total_questions:
        warnings.append(f"Different question counts ({pa.total_questions} vs {pb.total_questions}).")
    if abs(pa.evaluation_coverage_pct - pb.evaluation_coverage_pct) >= 25.0:
        warnings.append(
            f"Evaluation coverage differs significantly ({pa.evaluation_coverage_pct}% vs {pb.evaluation_coverage_pct}%)."
        )
    if pa.overall_score is None or pb.overall_score is None:
        warnings.append("Insufficient reliable evaluations in one or both sessions.")

    def _delta(b: Optional[float], a: Optional[float]) -> Optional[float]:
        return round(b - a, 2) if (a is not None and b is not None) else None

    return FairSessionComparisonResponse(
        session_a=pa,
        session_b=pb,
        comparable=(pa.category == pb.category and pa.difficulty == pb.difficulty and pa.overall_score is not None and pb.overall_score is not None),
        comparability_warnings=warnings,
        score_delta=_delta(pb.overall_score, pa.overall_score),
        technical_accuracy_delta=_delta(pb.technical_accuracy, pa.technical_accuracy),
        problem_solving_delta=_delta(pb.problem_solving, pa.problem_solving),
        communication_clarity_delta=_delta(pb.communication_clarity, pa.communication_clarity),
    )
