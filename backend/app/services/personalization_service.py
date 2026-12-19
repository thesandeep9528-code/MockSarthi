"""AI Personalization, Memory, Recommendation, Retention & Planning Service (Phase 17)."""

import re
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.core.logging import get_logger
from backend.app.models.adaptive import AdaptiveDifficultyStateRecord
from backend.app.models.analytics import PreparationRoadmapItemRecord
from backend.app.models.benchmark import SimulationBenchmarkRecord
from backend.app.models.interview import InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.personalization import (
    CandidatePersonalizationProfileRecord,
    PersonalizationMemoryRecord,
    PreparationPlanRecord,
    PreparationPlanTaskRecord,
    TopicRetentionRecord,
)
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.personalization import (
    InterviewSuggestionSummary,
    PersonalizationMemoryItem,
    PersonalizationProfileResponse,
    PlanTaskStatusUpdateRequest,
    PracticeRecommendationItem,
    PreparationPlanRequest,
    PreparationPlanResponse,
    PreparationPlanTaskItem,
    TopicLearningHistoryResponse,
    TopicRetentionItem,
)
from backend.app.services.analytics.performance_service import (
    CandidateEvaluationDataset,
    compute_category_analytics,
    load_candidate_dataset,
)
from backend.app.services.analytics.weakness_service import detect_mistake_patterns

logger = get_logger("services.personalization")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_key(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")
    return cleaned[:150] or "general"


def _upsert_memory(
    db: Session,
    *,
    candidate_session_id: str,
    memory_category: str,
    topic_key: str,
    title: str,
    content: str,
    evidence: Optional[dict[str, Any]] = None,
    source_session_id: Optional[str] = None,
    source_evaluation_id: Optional[str] = None,
    increment_count: bool = False,
) -> PersonalizationMemoryRecord:
    existing = db.execute(
        select(PersonalizationMemoryRecord).where(
            PersonalizationMemoryRecord.candidate_session_id == candidate_session_id,
            PersonalizationMemoryRecord.memory_category == memory_category,
            PersonalizationMemoryRecord.topic_key == topic_key,
        )
    ).scalar_one_or_none()
    now = _utcnow()
    if existing is None:
        rec = PersonalizationMemoryRecord(
            id=str(uuid.uuid4()),
            candidate_session_id=candidate_session_id,
            memory_category=memory_category,
            topic_key=topic_key,
            title=title[:255],
            content=content,
            evidence=evidence,
            source_session_id=source_session_id,
            source_evaluation_id=source_evaluation_id,
            occurrence_count=1,
            last_seen_at=now,
        )
        db.add(rec)
        return rec

    existing.title = title[:255]
    existing.content = content
    if evidence is not None:
        existing.evidence = evidence
    if source_session_id:
        existing.source_session_id = source_session_id
    if source_evaluation_id:
        existing.source_evaluation_id = source_evaluation_id
    if increment_count:
        existing.occurrence_count += 1
    existing.last_seen_at = now
    return existing


def _extract_resume_context(resume: Optional[ResumeRecord]) -> dict[str, Any]:
    if not resume or not isinstance(resume.structured_profile, dict):
        return {
            "skills": [],
            "projects": [],
            "experience_level": "Not specified",
        }
    sp = resume.structured_profile
    skills_obj = sp.get("skills") or {}
    skills: list[str] = []
    for key in (
        "programming_languages",
        "frameworks",
        "libraries",
        "databases",
        "ai_ml_genai_skills",
        "developer_tools",
        "other_technical_skills",
    ):
        for item in skills_obj.get(key) or []:
            if isinstance(item, str) and item not in skills:
                skills.append(item)

    projects: list[str] = []
    for p in sp.get("projects") or []:
        if isinstance(p, dict) and p.get("project_name"):
            projects.append(str(p["project_name"]))

    exp_list = sp.get("experience") or []
    exp_level = "Fresher / Internship" if not exp_list else f"{len(exp_list)} experience entry(s)"
    return {
        "skills": skills[:25],
        "projects": projects[:10],
        "experience_level": exp_level,
    }


def _extract_jd_gaps(jd: Optional[JobDescriptionAnalysisRecord]) -> list[str]:
    if not jd:
        return []
    gaps: list[str] = []
    for item in jd.missing_or_weak_requirements or []:
        if isinstance(item, dict):
            val = item.get("requirement") or item.get("skill") or item.get("name")
            if val:
                gaps.append(str(val))
        elif isinstance(item, str):
            gaps.append(item)
    return list(dict.fromkeys(gaps))[:15]


def _update_topic_retention(
    db: Session,
    candidate_session_id: str,
    dataset: CandidateEvaluationDataset,
) -> list[TopicRetentionRecord]:
    """Compute and persist topic retention states from reliable Phase 6 evaluations."""
    topic_samples: dict[str, list[tuple[str, float, str, datetime]]] = defaultdict(list)
    for sample in dataset.reliable_samples:
        score = sample.evaluation.overall_score
        if score is None:
            continue
        topic_name = (
            (sample.question.related_skill if sample.question else None)
            or (sample.question.related_concept if sample.question else None)
            or sample.category
        )
        topic_key = _normalize_key(topic_name)
        topic_samples[topic_key].append(
            (topic_name, float(score), sample.category, sample.evaluation.created_at)
        )

    records: list[TopicRetentionRecord] = []
    for topic_key, items in topic_samples.items():
        items.sort(key=lambda x: x[3])
        latest_name, latest_score, category, last_dt = items[-1]
        attempts = len(items)
        prev_score = items[-2][1] if attempts >= 2 else None

        if attempts < 2:
            status = "Not Enough Evidence"
        else:
            assert prev_score is not None
            delta = latest_score - prev_score
            if prev_score >= 75.0 and latest_score < 65.0:
                status = "Needs Reassessment"
            elif latest_score < 65.0:
                status = "Needs Reassessment"
            elif delta >= 8.0:
                status = "Improving"
            elif latest_score >= 75.0:
                status = "Consistent"
            else:
                status = "Needs Reassessment"

        existing = db.execute(
            select(TopicRetentionRecord).where(
                TopicRetentionRecord.candidate_session_id == candidate_session_id,
                TopicRetentionRecord.topic_key == topic_key,
            )
        ).scalar_one_or_none()

        if existing is None:
            existing = TopicRetentionRecord(
                id=str(uuid.uuid4()),
                candidate_session_id=candidate_session_id,
                topic_key=topic_key,
                topic_name=latest_name[:200],
                category=category[:80],
                retention_status=status,
                previous_score=prev_score,
                latest_score=round(latest_score, 1),
                attempt_count=attempts,
                last_practiced_at=last_dt,
            )
            db.add(existing)
        else:
            existing.topic_name = latest_name[:200]
            existing.category = category[:80]
            existing.retention_status = status
            existing.previous_score = prev_score
            existing.latest_score = round(latest_score, 1)
            existing.attempt_count = attempts
            existing.last_practiced_at = last_dt
        records.append(existing)
    return records


def refresh_personalization_profile(
    db: Session,
    settings: Settings,
    candidate_session_id: str,
    target_role: Optional[str] = None,
    completed_session_id: Optional[str] = None,
) -> PersonalizationProfileResponse:
    """Recompute and persist candidate personalization profile, memories, and retention."""
    profile = db.execute(
        select(CandidatePersonalizationProfileRecord).where(
            CandidatePersonalizationProfileRecord.candidate_session_id == candidate_session_id
        )
    ).scalar_one_or_none()

    if profile is None:
        profile = CandidatePersonalizationProfileRecord(
            id=str(uuid.uuid4()),
            candidate_session_id=candidate_session_id,
            target_role=target_role,
            profile_data={},
            processed_session_ids=[],
        )
        db.add(profile)
        db.flush()

    processed_ids = list(profile.processed_session_ids or [])
    if completed_session_id and completed_session_id in processed_ids:
        # Idempotent: already processed this completed session
        return get_personalization_profile(db, settings, candidate_session_id, target_role=profile.target_role)

    dataset = load_candidate_dataset(db, candidate_session_id, target_role=None)
    latest_session = dataset.sessions[-1] if dataset.sessions else None

    resolved_role = (
        (target_role or "").strip()
        or (latest_session.target_role if latest_session else None)
        or profile.target_role
        or "Software Developer"
    )
    resume_id = (
        (latest_session.resume_id if latest_session else None)
        or profile.resume_id
    )
    jd_id = (
        (latest_session.jd_analysis_id if latest_session else None)
        or profile.jd_analysis_id
    )

    if not resume_id:
        latest_resume = db.execute(
            select(ResumeRecord)
            .where(ResumeRecord.processing_status == "completed")
            .order_by(desc(ResumeRecord.created_at))
            .limit(1)
        ).scalar_one_or_none()
        if latest_resume:
            resume_id = latest_resume.id

    resume = db.get(ResumeRecord, resume_id) if resume_id else None
    jd = db.get(JobDescriptionAnalysisRecord, jd_id) if jd_id else None
    resume_ctx = _extract_resume_context(resume)

    # Category analytics & mistake patterns (reusing Phase 14)
    cat_analytics = compute_category_analytics(dataset.reliable_samples, settings)
    cat_scores = {c.category: round(c.average_score, 1) for c in cat_analytics}
    strongest_topics = [c.category for c in cat_analytics if c.average_score >= 75.0]
    weakest_topics = [c.category for c in cat_analytics if c.average_score < 65.0]

    mistakes = detect_mistake_patterns(dataset.reliable_samples, settings)
    repeated_mistakes = [m.pattern_label for m in mistakes]
    missing_concepts: list[str] = []
    for sample in dataset.reliable_samples:
        fb = sample.evaluation.feedback or {}
        for mc in fb.get("missing_concepts") or []:
            if isinstance(mc, str) and mc not in missing_concepts:
                missing_concepts.append(mc)

    # Adaptive difficulty states
    diff_map: dict[str, str] = {}
    if dataset.sessions:
        sess_ids = [s.id for s in dataset.sessions]
        diff_rows = db.execute(
            select(AdaptiveDifficultyStateRecord)
            .where(AdaptiveDifficultyStateRecord.session_id.in_(sess_ids))
            .order_by(desc(AdaptiveDifficultyStateRecord.updated_at))
        ).scalars().all()
        for dr in diff_rows:
            if dr.category_key not in diff_map:
                diff_map[dr.category_key] = dr.current_difficulty

    # Topic retention
    retention_rows = _update_topic_retention(db, candidate_session_id, dataset)
    improving_topics = [r.topic_name for r in retention_rows if r.retention_status == "Improving"]
    reassessment_topics = [r.topic_name for r in retention_rows if r.retention_status == "Needs Reassessment"]
    mastered_topics = [
        r.topic_name for r in retention_rows
        if r.retention_status == "Consistent" and (r.latest_score or 0) >= 80.0
    ]

    # Sync concise memories (deduplicated)
    for cat in strongest_topics:
        _upsert_memory(
            db,
            candidate_session_id=candidate_session_id,
            memory_category="strength",
            topic_key=_normalize_key(cat),
            title=f"Strong in {cat}",
            content=f"Average score {cat_scores.get(cat, 0):.1f}/100 across evaluated answers.",
            source_session_id=latest_session.id if latest_session else None,
        )
    for cat in weakest_topics:
        _upsert_memory(
            db,
            candidate_session_id=candidate_session_id,
            memory_category="weakness",
            topic_key=_normalize_key(cat),
            title=f"Needs improvement in {cat}",
            content=f"Average score {cat_scores.get(cat, 0):.1f}/100; prioritize targeted practice.",
            source_session_id=latest_session.id if latest_session else None,
        )
    for m in mistakes[:5]:
        _upsert_memory(
            db,
            candidate_session_id=candidate_session_id,
            memory_category="mistake",
            topic_key=_normalize_key(m.pattern_label),
            title=m.pattern_label,
            content=f"Occurred {m.occurrences} time(s); trend: {m.trend}, severity: {m.severity}.",
            source_session_id=latest_session.id if latest_session else None,
            increment_count=bool(completed_session_id),
        )
    for proj in resume_ctx["projects"][:4]:
        _upsert_memory(
            db,
            candidate_session_id=candidate_session_id,
            memory_category="project",
            topic_key=_normalize_key(proj),
            title=f"Project: {proj}",
            content=f"Resume project '{proj}' available for architecture and trade-off deep dives.",
        )
    if latest_session:
        _upsert_memory(
            db,
            candidate_session_id=candidate_session_id,
            memory_category="preference",
            topic_key="interview_preference",
            title=f"Preferred Mode: {latest_session.communication_mode}",
            content=f"Recent role: {resolved_role}, mode: {latest_session.communication_mode}, difficulty: {latest_session.difficulty}.",
            source_session_id=latest_session.id,
        )

    if completed_session_id and completed_session_id not in processed_ids:
        processed_ids.append(completed_session_id)

    profile.target_role = resolved_role
    profile.resume_id = resume_id
    profile.jd_analysis_id = jd_id
    profile.processed_session_ids = processed_ids
    if completed_session_id:
        profile.last_processed_session_id = completed_session_id
    profile.profile_data = {
        "relevant_technical_skills": resume_ctx["skills"],
        "relevant_projects": resume_ctx["projects"],
        "experience_level": resume_ctx["experience_level"],
        "strongest_topics": strongest_topics,
        "weakest_topics": weakest_topics,
        "repeated_mistakes": repeated_mistakes,
        "frequently_missing_concepts": missing_concepts[:10],
        "historical_category_performance": cat_scores,
        "current_difficulty_by_category": diff_map,
        "improving_topics": improving_topics,
        "topics_requiring_reassessment": reassessment_topics,
        "recently_mastered_concepts": mastered_topics,
    }
    db.commit()
    return get_personalization_profile(db, settings, candidate_session_id, target_role=resolved_role)


def on_interview_completed(
    db: Session,
    settings: Settings,
    session_record: InterviewSessionRecord,
) -> None:
    """Safely trigger continuous personalization update when an interview completes."""
    try:
        refresh_personalization_profile(
            db=db,
            settings=settings,
            candidate_session_id=session_record.candidate_session_id,
            target_role=session_record.target_role,
            completed_session_id=session_record.id,
        )
    except Exception as exc:
        logger.warning(
            "Non-blocking personalization refresh failed for session=%s: %s",
            session_record.id,
            exc.__class__.__name__,
        )


def _build_interview_suggestions(
    has_history: bool,
    weakest_topics: list[str],
    reassessment_topics: list[str],
) -> InterviewSuggestionSummary:
    if not has_history:
        return InterviewSuggestionSummary(
            recommended_interview_type="Mixed Technical + HR Interview",
            recommended_difficulty="Adaptive",
            recommended_categories=["Technical", "Project-Based"],
            rationale="Insufficient interview history; start with an Adaptive Mixed interview to establish a baseline.",
        )
    cats = list(dict.fromkeys(weakest_topics[:2] + (["Technical"] if not weakest_topics else [])))
    if reassessment_topics and "Technical" not in cats:
        cats.append("Technical")
    return InterviewSuggestionSummary(
        recommended_interview_type="Technical Interview" if weakest_topics else "Mixed Technical + HR Interview",
        recommended_difficulty="Adaptive",
        recommended_categories=cats[:3],
        rationale=(
            f"Prioritize weak/reassessment areas ({', '.join(cats[:3])}) with Adaptive difficulty."
            if weakest_topics or reassessment_topics
            else "Consistent baseline performance; continue with Adaptive Mixed practice."
        ),
    )


def get_personalization_profile(
    db: Session,
    settings: Settings,
    candidate_session_id: str,
    target_role: Optional[str] = None,
) -> PersonalizationProfileResponse:
    """Retrieve centralized candidate personalization profile."""
    profile = db.execute(
        select(CandidatePersonalizationProfileRecord).where(
            CandidatePersonalizationProfileRecord.candidate_session_id == candidate_session_id
        )
    ).scalar_one_or_none()

    if profile is None:
        return refresh_personalization_profile(db, settings, candidate_session_id, target_role=target_role)

    dataset = load_candidate_dataset(db, candidate_session_id, target_role=None)
    completed_count = len(dataset.completed_sessions)
    eval_count = len(dataset.reliable_samples)
    has_history = completed_count > 0 and eval_count > 0

    data = profile.profile_data or {}
    resume = db.get(ResumeRecord, profile.resume_id) if profile.resume_id else None

    memories_rows = db.execute(
        select(PersonalizationMemoryRecord)
        .where(PersonalizationMemoryRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(PersonalizationMemoryRecord.last_seen_at))
        .limit(25)
    ).scalars().all()

    plan = db.execute(
        select(PreparationPlanRecord)
        .where(PreparationPlanRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(PreparationPlanRecord.updated_at))
        .limit(1)
    ).scalar_one_or_none()
    completed_tasks = sum(1 for t in (plan.tasks if plan else []) if t.completion_status == "Completed")
    pending_tasks = sum(1 for t in (plan.tasks if plan else []) if t.completion_status != "Completed")

    roadmap_rows = db.execute(
        select(PreparationRoadmapItemRecord)
        .where(PreparationRoadmapItemRecord.candidate_session_id == candidate_session_id)
        .limit(10)
    ).scalars().all()
    prev_recs = [r.skill_or_topic for r in roadmap_rows]

    weakest = list(data.get("weakest_topics") or [])
    reassess = list(data.get("topics_requiring_reassessment") or [])

    return PersonalizationProfileResponse(
        candidate_session_id=candidate_session_id,
        has_sufficient_history=has_history,
        completed_interviews=completed_count,
        evaluated_answers=eval_count,
        resume_id=profile.resume_id,
        resume_filename=resume.original_filename if resume else None,
        jd_analysis_id=profile.jd_analysis_id,
        target_role=target_role or profile.target_role,
        relevant_technical_skills=list(data.get("relevant_technical_skills") or []),
        relevant_projects=list(data.get("relevant_projects") or []),
        experience_level=str(data.get("experience_level") or "Not specified"),
        strongest_topics=list(data.get("strongest_topics") or []),
        weakest_topics=weakest,
        repeated_mistakes=list(data.get("repeated_mistakes") or []),
        frequently_missing_concepts=list(data.get("frequently_missing_concepts") or []),
        historical_category_performance=dict(data.get("historical_category_performance") or {}),
        current_difficulty_by_category=dict(data.get("current_difficulty_by_category") or {}),
        improving_topics=list(data.get("improving_topics") or []),
        completed_tasks_count=completed_tasks,
        pending_tasks_count=pending_tasks,
        previously_recommended_topics=prev_recs,
        topics_requiring_reassessment=reassess,
        recently_mastered_concepts=list(data.get("recently_mastered_concepts") or []),
        interview_suggestions=_build_interview_suggestions(has_history, weakest, reassess),
        memories=[
            PersonalizationMemoryItem(
                id=m.id,
                memory_category=m.memory_category,  # type: ignore[arg-type]
                topic_key=m.topic_key,
                title=m.title,
                content=m.content,
                occurrence_count=m.occurrence_count,
                source_session_id=m.source_session_id,
                source_evaluation_id=m.source_evaluation_id,
                last_seen_at=m.last_seen_at,
            )
            for m in memories_rows
        ],
        updated_at=profile.updated_at,
    )


def get_practice_recommendations(
    db: Session,
    settings: Settings,
    candidate_session_id: str,
    target_role: Optional[str] = None,
) -> list[PracticeRecommendationItem]:
    """Deterministic, evidence-backed next practice recommendations."""
    prof = get_personalization_profile(db, settings, candidate_session_id, target_role=target_role)
    role = prof.target_role or "Software Developer"
    jd = db.get(JobDescriptionAnalysisRecord, prof.jd_analysis_id) if prof.jd_analysis_id else None
    jd_gaps = _extract_jd_gaps(jd)

    scored_recs: list[tuple[int, PracticeRecommendationItem]] = []
    seen_topics: set[str] = set()

    # 1. Weakest categories (High priority)
    for cat in prof.weakest_topics:
        key = _normalize_key(cat)
        if key in seen_topics:
            continue
        seen_topics.add(key)
        score = prof.historical_category_performance.get(cat, 0.0)
        scored_recs.append(
            (
                95,
                PracticeRecommendationItem(
                    topic=cat,
                    reason=f"Average score in {cat} is {score:.1f}/100 across evaluated answers.",
                    supporting_evidence=[f"Historical {cat} average: {score:.1f}/100"],
                    priority="High",
                    target_role_relevance=f"Core competency for {role}",
                    recommended_activity=f"Targeted {cat} mock questions & concept revision",
                    suggested_difficulty="Easy" if score < 50 else "Medium",
                    estimated_practice_minutes=20,
                    completion_status="Pending",
                ),
            )
        )

    # 2. Topics requiring reassessment
    for topic in prof.topics_requiring_reassessment:
        key = _normalize_key(topic)
        if key in seen_topics:
            continue
        seen_topics.add(key)
        scored_recs.append(
            (
                88,
                PracticeRecommendationItem(
                    topic=topic,
                    reason=f"Performance in {topic} dropped or remained unstable across attempts.",
                    supporting_evidence=[f"Retention status: Needs Reassessment"],
                    priority="High",
                    target_role_relevance=f"Retention check for {role}",
                    recommended_activity=f"Reassess {topic} with fresh questions",
                    suggested_difficulty="Medium",
                    estimated_practice_minutes=15,
                    completion_status="Pending",
                ),
            )
        )

    # 3. JD skill gaps
    for skill in jd_gaps:
        key = _normalize_key(skill)
        if key in seen_topics:
            continue
        seen_topics.add(key)
        scored_recs.append(
            (
                82,
                PracticeRecommendationItem(
                    topic=skill,
                    reason=f"'{skill}' is required/preferred in your saved Job Description but weakly evidenced.",
                    supporting_evidence=["Saved JD gap analysis"],
                    priority="High",
                    target_role_relevance=f"Directly requested in target JD for {role}",
                    recommended_activity=f"Concept revision and practical {skill} questions",
                    suggested_difficulty="Medium",
                    estimated_practice_minutes=20,
                    completion_status="Pending",
                ),
            )
        )

    # 4. Repeated mistakes / missing concepts
    for mistake in prof.repeated_mistakes[:3]:
        key = _normalize_key(mistake)
        if key in seen_topics:
            continue
        seen_topics.add(key)
        scored_recs.append(
            (
                75,
                PracticeRecommendationItem(
                    topic=mistake,
                    reason="Recurring mistake pattern detected across multiple evaluated answers.",
                    supporting_evidence=["Phase 14 recurring mistake detection"],
                    priority="Medium",
                    target_role_relevance=f"Improves answer accuracy for {role}",
                    recommended_activity="Review feedback & practice structured explanations",
                    suggested_difficulty="Medium",
                    estimated_practice_minutes=15,
                    completion_status="Pending",
                ),
            )
        )

    # 5. Project defense if resume has projects and no weak items filled list
    for proj in prof.relevant_projects[:2]:
        key = _normalize_key(proj)
        if key in seen_topics:
            continue
        seen_topics.add(key)
        scored_recs.append(
            (
                60,
                PracticeRecommendationItem(
                    topic=f"Project Deep-Dive: {proj}",
                    reason=f"Resume lists '{proj}'; practicing architecture & trade-off defense strengthens interviews.",
                    supporting_evidence=[f"Resume project: {proj}"],
                    priority="Medium",
                    target_role_relevance=f"Demonstrates applied experience for {role}",
                    recommended_activity="Project-Based mock interview",
                    suggested_difficulty="Medium",
                    estimated_practice_minutes=15,
                    completion_status="Pending",
                ),
            )
        )

    scored_recs.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored_recs[:6]]


def create_or_update_preparation_plan(
    db: Session,
    settings: Settings,
    request: PreparationPlanRequest,
) -> PreparationPlanResponse:
    """Generate a deterministic daily preparation plan respecting available time."""
    recs = get_practice_recommendations(
        db, settings, request.candidate_session_id, target_role=request.target_role
    )

    # Avoid repeating recently completed topics from previous plan
    prev_plan = db.execute(
        select(PreparationPlanRecord)
        .where(PreparationPlanRecord.candidate_session_id == request.candidate_session_id)
        .order_by(desc(PreparationPlanRecord.updated_at))
        .limit(1)
    ).scalar_one_or_none()
    recently_completed: set[str] = set()
    if prev_plan:
        for t in prev_plan.tasks:
            if t.completion_status == "Completed":
                recently_completed.add(_normalize_key(t.topic))

    candidates = [r for r in recs if _normalize_key(r.topic) not in recently_completed] or recs

    # If candidate has no history/resume/JD yet, provide 2 honest baseline tasks
    if not candidates:
        candidates = [
            PracticeRecommendationItem(
                topic=f"{request.target_role} Fundamentals",
                reason="No prior interview history yet; start with a baseline assessment.",
                supporting_evidence=["Baseline onboarding"],
                priority="Medium",
                target_role_relevance=f"Core baseline for {request.target_role}",
                recommended_activity="Technical or Mixed Adaptive interview",
                suggested_difficulty="Medium",
                estimated_practice_minutes=min(request.preferred_duration_minutes, request.daily_minutes),
                completion_status="Pending",
            )
        ]

    selected_tasks: list[PreparationPlanTaskRecord] = []
    used_minutes = 0
    budget = request.daily_minutes
    plan_id = str(uuid.uuid4())

    for idx, rec in enumerate(candidates, start=1):
        est = min(rec.estimated_practice_minutes, request.preferred_duration_minutes)
        est = max(10, est)
        if used_minutes + est > budget:
            continue
        selected_tasks.append(
            PreparationPlanTaskRecord(
                id=str(uuid.uuid4()),
                plan_id=plan_id,
                candidate_session_id=request.candidate_session_id,
                priority_rank=idx,
                topic=rec.topic[:200],
                activity_type=rec.recommended_activity[:80],
                reason=rec.reason,
                difficulty=rec.suggested_difficulty,
                estimated_minutes=est,
                completion_status="Pending",
            )
        )
        used_minutes += est
        if len(selected_tasks) >= 4:
            break

    plan = PreparationPlanRecord(
        id=plan_id,
        candidate_session_id=request.candidate_session_id,
        target_role=request.target_role.strip(),
        daily_minutes=request.daily_minutes,
        preferred_duration_minutes=request.preferred_duration_minutes,
        preparation_focus=request.preparation_focus.strip() or "Balanced",
        target_interview_date=request.target_interview_date,
        total_planned_minutes=used_minutes,
        tasks=selected_tasks,
    )
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return _to_plan_response(plan)


def get_latest_preparation_plan(
    db: Session,
    candidate_session_id: str,
) -> Optional[PreparationPlanResponse]:
    plan = db.execute(
        select(PreparationPlanRecord)
        .where(PreparationPlanRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(PreparationPlanRecord.updated_at))
        .limit(1)
    ).scalar_one_or_none()
    return _to_plan_response(plan) if plan else None


def update_plan_task_status(
    db: Session,
    task_id: str,
    request: PlanTaskStatusUpdateRequest,
) -> PreparationPlanTaskItem:
    task = db.get(PreparationPlanTaskRecord, task_id)
    if task is None:
        raise MockSarthiError("Preparation plan task not found.", status_code=404)
    if task.candidate_session_id != request.candidate_session_id:
        raise MockSarthiError("Access denied for this preparation task.", status_code=403)
    task.completion_status = request.completion_status
    task.completed_at = _utcnow() if request.completion_status == "Completed" else None
    db.commit()
    db.refresh(task)
    return PreparationPlanTaskItem(
        id=task.id,
        priority_rank=task.priority_rank,
        topic=task.topic,
        activity_type=task.activity_type,
        reason=task.reason,
        difficulty=task.difficulty,
        estimated_minutes=task.estimated_minutes,
        completion_status=task.completion_status,  # type: ignore[arg-type]
        completed_at=task.completed_at,
    )


def _to_plan_response(plan: PreparationPlanRecord) -> PreparationPlanResponse:
    return PreparationPlanResponse(
        id=plan.id,
        candidate_session_id=plan.candidate_session_id,
        target_role=plan.target_role,
        daily_minutes=plan.daily_minutes,
        preferred_duration_minutes=plan.preferred_duration_minutes,
        preparation_focus=plan.preparation_focus,
        target_interview_date=plan.target_interview_date,
        total_planned_minutes=plan.total_planned_minutes,
        tasks=[
            PreparationPlanTaskItem(
                id=t.id,
                priority_rank=t.priority_rank,
                topic=t.topic,
                activity_type=t.activity_type,
                reason=t.reason,
                difficulty=t.difficulty,
                estimated_minutes=t.estimated_minutes,
                completion_status=t.completion_status,  # type: ignore[arg-type]
                completed_at=t.completed_at,
            )
            for t in plan.tasks
        ],
        updated_at=plan.updated_at,
    )


def get_topic_learning_history(
    db: Session,
    candidate_session_id: str,
) -> TopicLearningHistoryResponse:
    rows = db.execute(
        select(TopicRetentionRecord)
        .where(TopicRetentionRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(TopicRetentionRecord.last_practiced_at))
    ).scalars().all()
    items = [
        TopicRetentionItem(
            topic_key=r.topic_key,
            topic_name=r.topic_name,
            category=r.category,
            retention_status=r.retention_status,  # type: ignore[arg-type]
            previous_score=r.previous_score,
            latest_score=r.latest_score,
            attempt_count=r.attempt_count,
            last_practiced_at=r.last_practiced_at,
        )
        for r in rows
    ]
    reassess = [i for i in items if i.retention_status == "Needs Reassessment"]
    return TopicLearningHistoryResponse(
        candidate_session_id=candidate_session_id,
        topics=items,
        reassessment_recommendations=reassess,
    )


def get_question_personalization_context(
    db: Session,
    candidate_session_id: Optional[str],
    target_role: str,
) -> Optional[dict[str, Any]]:
    """Return compact personalization signals for Phase 4 question generation (no extra LLM call)."""
    if not candidate_session_id:
        return None
    profile = db.execute(
        select(CandidatePersonalizationProfileRecord).where(
            CandidatePersonalizationProfileRecord.candidate_session_id == candidate_session_id
        )
    ).scalar_one_or_none()
    if profile is None:
        return None

    data = profile.profile_data or {}
    # Collect up to 12 recent question texts asked to this candidate to avoid repetition
    recent_q_rows = db.execute(
        select(GeneratedQuestionRecord.question_text)
        .join(QuestionSetRecord, QuestionSetRecord.id == GeneratedQuestionRecord.question_set_id)
        .join(InterviewSessionRecord, InterviewSessionRecord.question_set_id == QuestionSetRecord.id)
        .where(InterviewSessionRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(GeneratedQuestionRecord.created_at))
        .limit(12)
    ).scalars().all()

    return {
        "target_role": target_role,
        "weak_topics": list(data.get("weakest_topics") or [])[:5],
        "repeated_mistakes": list(data.get("repeated_mistakes") or [])[:5],
        "topics_requiring_reassessment": list(data.get("topics_requiring_reassessment") or [])[:5],
        "recently_mastered_concepts": list(data.get("recently_mastered_concepts") or [])[:5],
        "avoid_repeating_questions": list(dict.fromkeys(recent_q_rows))[:12],
    }
