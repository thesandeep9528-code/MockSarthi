"""Evidence-Based Interview Readiness Assessment Engine (Phase 14)."""

from collections import defaultdict
from datetime import datetime, timezone
import statistics
from typing import Optional

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.schemas.analytics import (
    ReadinessAssessmentResponse,
    ReadinessIndicator,
    ReadinessLabel,
)
from backend.app.services.analytics.performance_service import (
    CandidateEvaluationDataset,
    ReliableEvalSample,
    compute_voice_delivery_summary,
)

# Role-aware domain weights (summing to 1.0 over active domains)
ROLE_WEIGHTS_DEFAULT = {
    "Technical": 0.35,
    "Coding": 0.25,
    "Project Discussion": 0.20,
    "HR & Behavioral": 0.10,
    "Communication (Voice)": 0.10,
}

DIFFICULTY_FACTORS = {
    "Easy": 0.85,
    "Medium": 1.00,
    "Hard": 1.08,
}


def _classify_label(score: Optional[float], sufficient: bool, settings: Settings) -> ReadinessLabel:
    if not sufficient or score is None:
        return "Insufficient Evidence"
    if score >= settings.readiness_ready_threshold:
        return "Interview Ready"
    if score >= settings.readiness_developing_threshold:
        return "Developing"
    return "Needs Improvement"


def _compute_domain_indicator(
    domain: str,
    samples: list[ReliableEvalSample],
    settings: Settings,
    *,
    min_answers: int = 2,
    require_non_easy_for_ready: bool = True,
) -> ReadinessIndicator:
    if len(samples) < min_answers:
        return ReadinessIndicator(
            domain=domain,
            label="Insufficient Evidence",
            score=None,
            evaluated_answers=len(samples),
            sessions_covered=len({s.session.id for s in samples}),
            sufficient_evidence=False,
            evidence_summary=(
                f"Only {len(samples)} reliable answer(s) recorded; need at least {min_answers} "
                f"to assess {domain} readiness."
            ),
        )

    weighted_scores: list[float] = []
    raw_scores: list[float] = []
    sub_buckets: dict[str, list[float]] = defaultdict(list)
    difficulties_seen: set[str] = set()

    for s in samples:
        sc = float(s.evaluation.overall_score or 0.0)
        factor = DIFFICULTY_FACTORS.get(s.difficulty, 1.0)
        weighted_scores.append(min(100.0, sc * factor))
        raw_scores.append(sc)
        sub_buckets[s.subcategory].append(sc)
        difficulties_seen.add(s.difficulty)

    avg_weighted = sum(weighted_scores) / len(weighted_scores)
    # Consistency penalty: high variance reduces readiness slightly
    stdev = statistics.pstdev(raw_scores) if len(raw_scores) > 1 else 0.0
    consistency_penalty = min(8.0, stdev * 0.25)
    final_score = round(max(0.0, min(100.0, avg_weighted - consistency_penalty)), 2)

    label = _classify_label(final_score, True, settings)
    # Never award "Interview Ready" from Easy-only evidence
    if require_non_easy_for_ready and label == "Interview Ready" and difficulties_seen == {"Easy"}:
        label = "Developing"

    strong_skills = [
        k for k, vals in sub_buckets.items() if (sum(vals) / len(vals)) >= settings.readiness_ready_threshold
    ]
    weak_skills = [
        k for k, vals in sub_buckets.items() if (sum(vals) / len(vals)) < settings.readiness_developing_threshold
    ]

    sessions_covered = len({s.session.id for s in samples})
    return ReadinessIndicator(
        domain=domain,
        label=label,
        score=final_score,
        evaluated_answers=len(samples),
        sessions_covered=sessions_covered,
        sufficient_evidence=True,
        evidence_summary=(
            f"{len(samples)} evaluated answer(s) across {sessions_covered} session(s); "
            f"difficulties: {', '.join(sorted(difficulties_seen))}."
        ),
        strong_skills=sorted(strong_skills)[:6],
        weak_skills=sorted(weak_skills)[:6],
    )


def assess_interview_readiness(
    db: Session,
    dataset: CandidateEvaluationDataset,
    candidate_session_id: str,
    settings: Settings,
    target_role: Optional[str] = None,
) -> ReadinessAssessmentResponse:
    """Compute evidence-based readiness indicators and overall readiness without fabricating scores."""
    samples = dataset.reliable_samples
    tech_samples = [
        s for s in samples
        if s.category in {"Technical", "Problem-Solving", "Scenario-Based", "Mixed"}
    ]
    coding_samples = [s for s in samples if s.category == "Coding"]
    project_samples = [s for s in samples if s.category == "Project-Based"]
    hr_beh_samples = [s for s in samples if s.category in {"HR", "Behavioral"}]

    indicators = [
        _compute_domain_indicator("Technical", tech_samples, settings),
        _compute_domain_indicator("Coding", coding_samples, settings),
        _compute_domain_indicator("Project Discussion", project_samples, settings),
        _compute_domain_indicator(
            "HR & Behavioral",
            hr_beh_samples,
            settings,
            require_non_easy_for_ready=False,
        ),
    ]

    # Voice communication readiness ONLY when sufficient voice evidence exists
    voice_summary = compute_voice_delivery_summary(db, dataset.sessions)
    if voice_summary.available and voice_summary.voice_turns_count >= 2:
        wpm = voice_summary.average_speaking_pace_wpm or 125.0
        filler = voice_summary.average_filler_words_per_min or 0.0
        pace_score = 90.0 if 100.0 <= wpm <= 165.0 else 72.0
        filler_penalty = min(25.0, filler * 4.0)
        comm_score = round(max(0.0, min(100.0, pace_score - filler_penalty)), 2)
        indicators.append(
            ReadinessIndicator(
                domain="Communication (Voice)",
                label=_classify_label(comm_score, True, settings),
                score=comm_score,
                evaluated_answers=voice_summary.voice_turns_count,
                sessions_covered=len({s.id for s in dataset.sessions if s.communication_mode in {"voice", "video"}}),
                sufficient_evidence=True,
                evidence_summary=(
                    f"{voice_summary.voice_turns_count} voice turn(s); "
                    f"avg pace {voice_summary.average_speaking_pace_wpm or 'N/A'} WPM."
                ),
            )
        )
    else:
        indicators.append(
            ReadinessIndicator(
                domain="Communication (Voice)",
                label="Insufficient Evidence",
                score=None,
                evaluated_answers=voice_summary.voice_turns_count,
                sessions_covered=0,
                sufficient_evidence=False,
                evidence_summary="Requires at least 2 completed voice/video turns (text answers excluded).",
            )
        )

    completed_count = len(dataset.completed_sessions)
    eval_count = len(samples)
    difficulties_all = {s.difficulty for s in samples}

    # Overall readiness requires minimum completed sessions and evaluated answers
    sufficient_overall = (
        completed_count >= settings.analytics_min_sessions_for_readiness
        and eval_count >= settings.analytics_min_answers_for_readiness
    )

    active_weighted_sum = 0.0
    active_weight_total = 0.0
    for ind in indicators:
        if ind.sufficient_evidence and ind.score is not None:
            w = ROLE_WEIGHTS_DEFAULT.get(ind.domain, 0.15)
            active_weighted_sum += ind.score * w
            active_weight_total += w

    overall_score: Optional[float] = None
    if sufficient_overall and active_weight_total > 0:
        overall_score = round(active_weighted_sum / active_weight_total, 2)

    overall_label = _classify_label(overall_score, sufficient_overall, settings)
    if overall_label == "Interview Ready" and difficulties_all == {"Easy"}:
        overall_label = "Developing"

    return ReadinessAssessmentResponse(
        candidate_session_id=candidate_session_id,
        target_role=target_role,
        methodology_version=settings.analytics_methodology_version,
        overall_label=overall_label,
        overall_score=overall_score,
        completed_interviews=completed_count,
        evaluated_answers=eval_count,
        indicators=indicators,
        thresholds={
            "interview_ready_min": settings.readiness_ready_threshold,
            "developing_min": settings.readiness_developing_threshold,
            "min_completed_sessions": float(settings.analytics_min_sessions_for_readiness),
            "min_evaluated_answers": float(settings.analytics_min_answers_for_readiness),
        },
        assessed_at=datetime.now(timezone.utc),
    )
