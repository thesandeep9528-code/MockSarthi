"""Personalized Preparation Roadmap Generator & Status Persistence (Phase 14)."""

from typing import Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.models.analytics import AnalyticsSnapshotRecord, PreparationRoadmapItemRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.schemas.analytics import (
    AnalyticsOverviewResponse,
    MistakePatternItem,
    ReadinessAssessmentResponse,
    RoadmapItemResponse,
)
from backend.app.services.analytics.performance_service import (
    CandidateEvaluationDataset,
    compute_category_analytics,
    compute_coding_performance,
    compute_difficulty_breakdown,
    compute_score_trend,
    compute_session_trends,
    compute_technical_dimensions,
    compute_voice_delivery_summary,
    load_candidate_dataset,
)
from backend.app.services.analytics.readiness_service import assess_interview_readiness
from backend.app.services.analytics.weakness_service import detect_mistake_patterns


def _to_roadmap_response(rec: PreparationRoadmapItemRecord) -> RoadmapItemResponse:
    return RoadmapItemResponse(
        id=rec.id,
        skill_or_topic=rec.skill_or_topic,
        target_role=rec.target_role,
        why_needed=rec.why_needed,
        supporting_evidence=rec.supporting_evidence or [],
        priority=rec.priority,  # type: ignore[arg-type]
        priority_score=rec.priority_score,
        suggested_activity=rec.suggested_activity,
        suggested_question_type=rec.suggested_question_type,
        target_difficulty=rec.target_difficulty,
        completion_status=rec.completion_status,  # type: ignore[arg-type]
        created_at=rec.created_at,
        updated_at=rec.updated_at,
    )


def _get_latest_jd_missing_skills(db: Session, dataset: CandidateEvaluationDataset) -> set[str]:
    jd_ids = [s.jd_analysis_id for s in dataset.sessions if s.jd_analysis_id]
    if not jd_ids:
        return set()
    jd = db.get(JobDescriptionAnalysisRecord, jd_ids[-1])
    if not jd or not jd.missing_or_weak_requirements:
        return set()
    missing = jd.missing_or_weak_requirements
    skills: set[str] = set()
    if isinstance(missing, list):
        for item in missing:
            if isinstance(item, str):
                skills.add(item.lower())
            elif isinstance(item, dict):
                val = item.get("skill") or item.get("requirement") or item.get("name") or item.get("jd_item")
                if val:
                    skills.add(str(val).lower())
    elif isinstance(missing, dict):
        for item in missing.get("missing_skills", []):
            if isinstance(item, str):
                skills.add(item.lower())
            elif isinstance(item, dict) and item.get("skill"):
                skills.add(str(item["skill"]).lower())
    return skills


def sync_preparation_roadmap(
    db: Session,
    candidate_session_id: str,
    dataset: CandidateEvaluationDataset,
    weaknesses: list[MistakePatternItem],
    readiness: ReadinessAssessmentResponse,
    settings: Settings,
    target_role: Optional[str] = None,
) -> list[RoadmapItemResponse]:
    """Generate/update prioritized roadmap items while preserving user completion_status."""
    jd_missing = _get_latest_jd_missing_skills(db, dataset)
    existing_rows = list(
        db.execute(
            select(PreparationRoadmapItemRecord).where(
                PreparationRoadmapItemRecord.candidate_session_id == candidate_session_id
            )
        ).scalars().all()
    )
    existing_by_key = {r.topic_key: r for r in existing_rows}

    candidates: list[dict] = []

    # 1. Items from recurring mistake patterns
    for w in weaknesses:
        cat = w.related_categories[0] if w.related_categories else "Technical"
        role_boost = 15.0 if (target_role and any(tok in w.pattern_label.lower() for tok in target_role.lower().split())) else 0.0
        jd_boost = 20.0 if any(ms in w.pattern_label.lower() for ms in jd_missing) else 0.0
        trend_boost = 12.0 if w.trend == "worsening" else (5.0 if w.trend == "stable" else 0.0)
        sev_base = 70.0 if w.severity == "high" else (55.0 if w.severity == "medium" else 40.0)
        pscore = min(100.0, sev_base + min(15.0, w.occurrences * 3.0) + role_boost + jd_boost + trend_boost)

        prio = "high" if pscore >= 75.0 else ("medium" if pscore >= 55.0 else "low")
        target_diff = "Easy" if w.severity == "high" else "Medium"
        candidates.append(
            {
                "topic_key": f"weakness_{w.pattern_key}",
                "skill_or_topic": w.pattern_label[:180],
                "why_needed": (
                    f"Recurring {w.pattern_kind.replace('_', ' ')} observed {w.occurrences} time(s) "
                    f"across {w.session_count} interview(s) (trend: {w.trend})."
                ),
                "supporting_evidence": w.sample_evidence[:3],
                "priority": prio,
                "priority_score": round(pscore, 1),
                "suggested_activity": (
                    f"Practice focused {cat} mock questions specifically addressing: {w.pattern_label}."
                ),
                "suggested_question_type": cat,
                "target_difficulty": target_diff,
            }
        )

    # 2. Items from weak readiness domains
    for ind in readiness.indicators:
        if ind.sufficient_evidence and ind.label in {"Needs Improvement", "Developing"}:
            pscore = 80.0 if ind.label == "Needs Improvement" else 60.0
            qtype = "Coding" if ind.domain == "Coding" else ("Project-Based" if ind.domain == "Project Discussion" else "Technical")
            candidates.append(
                {
                    "topic_key": f"domain_{ind.domain.lower().replace(' ', '_')}",
                    "skill_or_topic": f"Strengthen {ind.domain} Interviews",
                    "why_needed": (
                        f"{ind.domain} readiness is '{ind.label}' (score: {ind.score}/100). "
                        f"Weak areas: {', '.join(ind.weak_skills) if ind.weak_skills else 'general depth'}."
                    ),
                    "supporting_evidence": [ind.evidence_summary],
                    "priority": "high" if ind.label == "Needs Improvement" else "medium",
                    "priority_score": pscore,
                    "suggested_activity": f"Run a targeted {qtype} practice session at Medium difficulty.",
                    "suggested_question_type": qtype,
                    "target_difficulty": "Medium",
                }
            )

    # 3. Items from Phase 3 JD missing skills (if JD was attached)
    for skill in sorted(jd_missing)[:3]:
        candidates.append(
            {
                "topic_key": f"jd_missing_{skill.replace(' ', '_')}",
                "skill_or_topic": f"JD Requirement: {skill.title()}",
                "why_needed": f"Identified as missing or weakly evidenced in your target Job Description analysis.",
                "supporting_evidence": [f"Target JD gap: {skill}"],
                "priority": "high",
                "priority_score": 82.0,
                "suggested_activity": f"Review fundamentals of {skill} and run a Technical mock round on {skill}.",
                "suggested_question_type": "Technical",
                "target_difficulty": "Medium",
            }
        )

    # 4. If insufficient evidence overall, guide candidate to complete baseline sessions
    if not candidates and readiness.overall_label == "Insufficient Evidence":
        candidates.append(
            {
                "topic_key": "baseline_coverage",
                "skill_or_topic": f"Complete Baseline Mock Interviews ({target_role or 'Target Role'})",
                "why_needed": (
                    f"Only {readiness.completed_interviews} completed session(s) and {readiness.evaluated_answers} "
                    f"evaluated answer(s) recorded."
                ),
                "supporting_evidence": ["Minimum 2 completed sessions and 4 evaluated answers required for readiness."],
                "priority": "high",
                "priority_score": 85.0,
                "suggested_activity": "Complete a Mixed or Technical mock interview in Practice Mode.",
                "suggested_question_type": "Mixed",
                "target_difficulty": "Medium",
            }
        )

    for c in candidates:
        rec = existing_by_key.get(c["topic_key"])
        if rec is None:
            rec = PreparationRoadmapItemRecord(
                id=str(uuid.uuid4()),
                candidate_session_id=candidate_session_id,
                topic_key=c["topic_key"],
                skill_or_topic=c["skill_or_topic"],
                target_role=target_role,
                why_needed=c["why_needed"],
                supporting_evidence=c["supporting_evidence"],
                priority=c["priority"],
                priority_score=c["priority_score"],
                suggested_activity=c["suggested_activity"],
                suggested_question_type=c["suggested_question_type"],
                target_difficulty=c["target_difficulty"],
                completion_status="Not Started",
            )
            db.add(rec)
        else:
            rec.skill_or_topic = c["skill_or_topic"]
            rec.target_role = target_role or rec.target_role
            rec.why_needed = c["why_needed"]
            rec.supporting_evidence = c["supporting_evidence"]
            rec.priority = c["priority"]
            rec.priority_score = c["priority_score"]
            rec.suggested_activity = c["suggested_activity"]
            rec.suggested_question_type = c["suggested_question_type"]
            rec.target_difficulty = c["target_difficulty"]

    db.commit()

    updated = list(
        db.execute(
            select(PreparationRoadmapItemRecord)
            .where(PreparationRoadmapItemRecord.candidate_session_id == candidate_session_id)
            .order_by(desc(PreparationRoadmapItemRecord.priority_score))
        ).scalars().all()
    )
    return [_to_roadmap_response(r) for r in updated]


def update_roadmap_item_status(
    db: Session,
    item_id: str,
    completion_status: str,
    candidate_session_id: Optional[str] = None,
) -> RoadmapItemResponse:
    rec = db.get(PreparationRoadmapItemRecord, item_id)
    if rec is None:
        raise MockSarthiError("Roadmap item not found.", status_code=404)
    if candidate_session_id and rec.candidate_session_id != candidate_session_id:
        raise MockSarthiError("Access denied for this roadmap item.", status_code=403)

    rec.completion_status = completion_status
    db.commit()
    db.refresh(rec)
    return _to_roadmap_response(rec)


def build_analytics_overview_and_snapshot(
    db: Session,
    candidate_session_id: str,
    settings: Settings,
    *,
    target_role: Optional[str] = None,
    persist_snapshot: bool = False,
) -> AnalyticsOverviewResponse:
    dataset = load_candidate_dataset(db, candidate_session_id, target_role=target_role)
    samples = dataset.reliable_samples
    scores = [float(s.evaluation.overall_score) for s in samples if s.evaluation.overall_score is not None]
    overall_avg = round(sum(scores) / len(scores), 2) if scores else None

    points = compute_session_trends(dataset)
    trend_dir, imp_delta = compute_score_trend(points)
    cats = compute_category_analytics(samples, settings, include_insufficient=False)
    strongest_cat = max(cats, key=lambda c: c.average_score).category if cats else None
    weakest_cat = min(cats, key=lambda c: c.average_score).category if cats else None

    readiness = assess_interview_readiness(
        db,
        dataset,
        candidate_session_id,
        settings,
        target_role=target_role,
    )
    weaknesses = detect_mistake_patterns(samples, settings)

    if persist_snapshot:
        snap = AnalyticsSnapshotRecord(
            id=str(uuid.uuid4()),
            candidate_session_id=candidate_session_id,
            target_role=target_role,
            methodology_version=settings.analytics_methodology_version,
            completed_interviews_count=len(dataset.completed_sessions),
            evaluated_answers_count=len(samples),
            overall_readiness_label=readiness.overall_label,
            overall_readiness_score=readiness.overall_score,
            readiness_payload=readiness.model_dump(mode="json"),
            weaknesses_payload=[w.model_dump(mode="json") for w in weaknesses],
        )
        db.add(snap)
        db.commit()
        sync_preparation_roadmap(
            db,
            candidate_session_id,
            dataset,
            weaknesses,
            readiness,
            settings,
            target_role=target_role,
        )

    return AnalyticsOverviewResponse(
        candidate_session_id=candidate_session_id,
        methodology_version=settings.analytics_methodology_version,
        completed_interviews=len(dataset.completed_sessions),
        total_sessions=len(dataset.sessions),
        evaluated_answers=len(samples),
        excluded_failed_evaluations=dataset.excluded_failed_count,
        excluded_low_confidence_evaluations=dataset.excluded_low_confidence_count,
        overall_average_score=overall_avg,
        overall_trend=trend_dir,
        improvement_delta=imp_delta,
        strongest_category=strongest_cat,
        weakest_category=weakest_cat,
        technical_dimensions=compute_technical_dimensions(samples),
        coding_performance=compute_coding_performance(samples),
        voice_delivery=compute_voice_delivery_summary(db, dataset.sessions),
        difficulty_breakdown=compute_difficulty_breakdown(samples),
        readiness=readiness,
    )
