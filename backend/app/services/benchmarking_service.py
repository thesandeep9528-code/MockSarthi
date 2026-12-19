"""Real-World Interview Simulation & Benchmarking Service (Phase 15)."""

from datetime import datetime, timezone
from typing import Optional
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.models.benchmark import SimulationBenchmarkRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.schemas.benchmark import (
    BenchmarkBand,
    BenchmarkReportResponse,
    DimensionBenchmarkComparison,
    HistoricalBenchmarkComparisonResponse,
    RoleBenchmarkProfile,
    SimulationStructurePlan,
    SimulationType,
    TargetLevel,
)
from backend.app.services.analytics.performance_service import (
    ReliableEvalSample,
    compute_category_analytics,
    compute_technical_dimensions,
    load_candidate_dataset,
)
from backend.app.services.analytics.weakness_service import detect_mistake_patterns
from backend.app.services.interview.controller import (
    _assert_session_ownership,
    _get_session_or_404,
)

BENCHMARK_VERSION = "15.0"

ROLE_BENCHMARK_PROFILES: dict[str, RoleBenchmarkProfile] = {
    "Python Developer": RoleBenchmarkProfile(
        profile_name="Python Developer",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Coding Ability",
            "Project Understanding",
            "Communication Clarity",
        ],
        dimension_weights={
            "Technical Accuracy": 0.25,
            "Conceptual Understanding": 0.20,
            "Problem-Solving": 0.20,
            "Coding Ability": 0.15,
            "Project Understanding": 0.10,
            "Communication Clarity": 0.10,
        },
        expected_skills=["Python", "OOP", "Data Structures", "APIs", "SQL"],
        expected_score_by_level={"Internship": 68.0, "Entry-level/Fresher": 74.0, "Junior-level": 80.0},
    ),
    "Backend Developer": RoleBenchmarkProfile(
        profile_name="Backend Developer",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Coding Ability",
            "Project Understanding",
            "Communication Clarity",
        ],
        dimension_weights={
            "Technical Accuracy": 0.25,
            "Conceptual Understanding": 0.20,
            "Problem-Solving": 0.20,
            "Coding Ability": 0.15,
            "Project Understanding": 0.12,
            "Communication Clarity": 0.08,
        },
        expected_skills=["FastAPI", "REST APIs", "PostgreSQL", "SQL", "DBMS", "Caching"],
        expected_score_by_level={"Internship": 68.0, "Entry-level/Fresher": 75.0, "Junior-level": 81.0},
    ),
    "GenAI Engineer": RoleBenchmarkProfile(
        profile_name="GenAI Engineer",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Project Understanding",
            "Communication Clarity",
        ],
        dimension_weights={
            "Technical Accuracy": 0.25,
            "Conceptual Understanding": 0.25,
            "Problem-Solving": 0.20,
            "Project Understanding": 0.20,
            "Communication Clarity": 0.10,
        },
        expected_skills=["LLMs", "Prompt Engineering", "RAG", "Embeddings", "Python", "APIs"],
        expected_score_by_level={"Internship": 68.0, "Entry-level/Fresher": 75.0, "Junior-level": 82.0},
    ),
    "AI/ML Intern": RoleBenchmarkProfile(
        profile_name="AI/ML Intern",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Project Understanding",
            "Communication Clarity",
        ],
        dimension_weights={
            "Technical Accuracy": 0.25,
            "Conceptual Understanding": 0.25,
            "Problem-Solving": 0.20,
            "Project Understanding": 0.20,
            "Communication Clarity": 0.10,
        },
        expected_skills=["Python", "Machine Learning", "Statistics", "NumPy/Pandas", "Model Evaluation"],
        expected_score_by_level={"Internship": 66.0, "Entry-level/Fresher": 73.0, "Junior-level": 79.0},
    ),
    "Data Analyst": RoleBenchmarkProfile(
        profile_name="Data Analyst",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Project Understanding",
            "Communication Clarity",
        ],
        dimension_weights={
            "Technical Accuracy": 0.25,
            "Conceptual Understanding": 0.20,
            "Problem-Solving": 0.25,
            "Project Understanding": 0.15,
            "Communication Clarity": 0.15,
        },
        expected_skills=["SQL", "DBMS", "Python", "Data Cleaning", "Metrics & Reporting"],
        expected_score_by_level={"Internship": 66.0, "Entry-level/Fresher": 72.0, "Junior-level": 78.0},
    ),
    "Software Developer": RoleBenchmarkProfile(
        profile_name="Software Developer",
        relevant_dimensions=[
            "Technical Accuracy",
            "Conceptual Understanding",
            "Problem-Solving",
            "Coding Ability",
            "Project Understanding",
            "Communication Clarity",
            "Behavioral Responses",
        ],
        dimension_weights={
            "Technical Accuracy": 0.20,
            "Conceptual Understanding": 0.18,
            "Problem-Solving": 0.20,
            "Coding Ability": 0.17,
            "Project Understanding": 0.10,
            "Communication Clarity": 0.08,
            "Behavioral Responses": 0.07,
        },
        expected_skills=["DSA", "OOP", "DBMS", "Problem-Solving", "System Fundamentals"],
        expected_score_by_level={"Internship": 67.0, "Entry-level/Fresher": 74.0, "Junior-level": 80.0},
    ),
}

SIMULATION_CATEGORY_MAP: dict[str, str] = {
    "Technical Interview": "Technical",
    "Coding and Problem-Solving Interview": "Coding",
    "Project Deep-Dive Interview": "Project-Based",
    "HR and Behavioral Interview": "Behavioral",
    "Mixed Technical + HR Interview": "Mixed",
}


def list_role_benchmark_profiles() -> list[RoleBenchmarkProfile]:
    return list(ROLE_BENCHMARK_PROFILES.values())


def resolve_role_profile(role_or_profile: Optional[str]) -> RoleBenchmarkProfile:
    if role_or_profile:
        if role_or_profile in ROLE_BENCHMARK_PROFILES:
            return ROLE_BENCHMARK_PROFILES[role_or_profile]
        low = role_or_profile.lower()
        for name, prof in ROLE_BENCHMARK_PROFILES.items():
            if name.lower() in low or any(tok in low for tok in name.lower().split()):
                return prof
    return ROLE_BENCHMARK_PROFILES["Software Developer"]


def plan_simulation_structure(
    simulation_type: SimulationType,
    target_level: TargetLevel,
    duration_minutes: int,
) -> SimulationStructurePlan:
    """Select realistic interview sections based on simulation type and duration."""
    if simulation_type == "Technical Interview":
        sections = ["Introduction", "Fundamentals", "Technical Knowledge", "Scenario-Based Questions", "Candidate Questions & Conclusion"]
    elif simulation_type == "Coding and Problem-Solving Interview":
        sections = ["Introduction", "Practical Problem-Solving", "Edge Cases & Complexity", "Candidate Questions & Conclusion"]
    elif simulation_type == "Project Deep-Dive Interview":
        sections = ["Introduction", "Project Architecture & Decisions", "Trade-offs & Debugging", "Candidate Questions & Conclusion"]
    elif simulation_type == "HR and Behavioral Interview":
        sections = ["Introduction", "HR & Motivation", "Behavioral (STAR) Scenarios", "Candidate Questions & Conclusion"]
    else:
        sections = ["Introduction", "Fundamentals", "Technical Knowledge", "Project Discussion", "HR/Behavioral Discussion", "Candidate Questions & Conclusion"]

    if duration_minutes <= 15 and len(sections) > 4:
        sections = [sections[0], sections[1], sections[2], sections[-1]]

    return SimulationStructurePlan(
        simulation_type=simulation_type,
        target_level=target_level,
        duration_minutes=duration_minutes,
        sections=sections,
        mapped_question_category=SIMULATION_CATEGORY_MAP[simulation_type],
    )


def _classify_band(score: Optional[float], expected: float, sufficient: bool = True) -> BenchmarkBand:
    if not sufficient or score is None:
        return "Insufficient Evidence"
    if score >= expected + 10.0:
        return "Above Expected"
    if score >= expected:
        return "Meets Expected"
    if score >= expected - 10.0:
        return "Approaching Expected"
    return "Below Expected"


def _infer_simulation_type(category: str) -> str:
    rev = {v: k for k, v in SIMULATION_CATEGORY_MAP.items()}
    if category in rev:
        return rev[category]
    if category == "HR":
        return "HR and Behavioral Interview"
    return "Mixed Technical + HR Interview"


def _dimension_scores_for_session(samples: list[ReliableEvalSample]) -> dict[str, Optional[float]]:
    dims = compute_technical_dimensions(samples)
    coding_vals = [
        float(s.evaluation.overall_score)
        for s in samples
        if s.category == "Coding" and s.evaluation.overall_score is not None
    ]
    project_vals = [
        float(s.evaluation.overall_score)
        for s in samples
        if s.category == "Project-Based" and s.evaluation.overall_score is not None
    ]
    beh_vals = [
        float(s.evaluation.overall_score)
        for s in samples
        if s.category in {"HR", "Behavioral"} and s.evaluation.overall_score is not None
    ]

    def _mean(vals: list[float]) -> Optional[float]:
        return round(sum(vals) / len(vals), 2) if vals else None

    return {
        "Technical Accuracy": dims.technical_accuracy,
        "Conceptual Understanding": dims.conceptual_understanding,
        "Problem-Solving": dims.problem_solving_and_reasoning,
        "Coding Ability": _mean(coding_vals),
        "Project Understanding": _mean(project_vals),
        "Communication Clarity": dims.communication_clarity,
        "Behavioral Responses": _mean(beh_vals),
    }


def generate_session_benchmark(
    db: Session,
    session_id: str,
    settings: Settings,
    *,
    profile_name: Optional[str] = None,
    target_level: TargetLevel = "Internship",
    simulation_type: Optional[SimulationType] = None,
    candidate_session_id: Optional[str] = None,
    force_recompute: bool = False,
) -> BenchmarkReportResponse:
    """Compute (or return persisted) internal practice benchmark report for a session."""
    sess = _get_session_or_404(db, session_id)
    _assert_session_ownership(sess, candidate_session_id)

    if not force_recompute:
        existing = db.execute(
            select(SimulationBenchmarkRecord).where(SimulationBenchmarkRecord.session_id == session_id)
        ).scalar_one_or_none()
        if existing is not None and existing.report_payload:
            return BenchmarkReportResponse.model_validate(existing.report_payload)

    profile = resolve_role_profile(profile_name or sess.target_role)
    sim_type = simulation_type or _infer_simulation_type(sess.category)
    expected_target = profile.expected_score_by_level.get(target_level, 68.0)

    owner = candidate_session_id or sess.candidate_session_id or "default"
    dataset = load_candidate_dataset(db, owner)
    sess_samples = [s for s in dataset.reliable_samples if s.session.id == session_id]

    jd_used = False
    jd_skills: list[str] = []
    if sess.jd_analysis_id:
        jd = db.get(JobDescriptionAnalysisRecord, sess.jd_analysis_id)
        if jd and jd.extracted_jd_profile:
            jd_used = True
            req = jd.extracted_jd_profile.get("required_skills") or {}
            if isinstance(req, dict):
                for vals in req.values():
                    if isinstance(vals, list):
                        jd_skills.extend(str(v) for v in vals)

    evaluated_count = len(sess_samples)
    coverage_pct = round((evaluated_count / max(1, sess.total_questions)) * 100.0, 1)
    sufficient = evaluated_count >= profile.minimum_evaluated_answers

    dim_values = _dimension_scores_for_session(sess_samples)
    comparisons: list[DimensionBenchmarkComparison] = []
    weighted_sum = 0.0
    weight_total = 0.0

    for dim_name in profile.relevant_dimensions:
        c_score = dim_values.get(dim_name)
        diff = round(c_score - expected_target, 2) if c_score is not None else None
        status = _classify_band(c_score, expected_target, sufficient=(c_score is not None and sufficient))
        comparisons.append(
            DimensionBenchmarkComparison(
                dimension=dim_name,
                candidate_score=c_score,
                expected_benchmark=expected_target,
                difference=diff,
                status=status,
            )
        )
        if c_score is not None:
            w = profile.dimension_weights.get(dim_name, 0.1)
            weighted_sum += c_score * w
            weight_total += w

    overall_score: Optional[float] = None
    if sufficient and sess_samples:
        if weight_total > 0:
            overall_score = round(weighted_sum / weight_total, 2)
        else:
            raw = [float(s.evaluation.overall_score) for s in sess_samples if s.evaluation.overall_score is not None]
            overall_score = round(sum(raw) / len(raw), 2) if raw else None

    overall_band = _classify_band(overall_score, expected_target, sufficient=sufficient)

    # Role readiness & skills from observed subcategories
    cats = compute_category_analytics(sess_samples, settings, include_insufficient=True)
    sub_scores: dict[str, float] = {}
    for c in cats:
        sub_scores.update(c.subcategory_breakdown)

    strongest_skills = [k for k, v in sorted(sub_scores.items(), key=lambda x: x[1], reverse=True) if v >= expected_target][:5]
    weakest_skills = [k for k, v in sorted(sub_scores.items(), key=lambda x: x[1]) if v < expected_target][:5]

    strong_answers: list[str] = []
    weak_answers: list[str] = []
    missing_concepts: list[str] = []
    for s in sess_samples:
        sc = float(s.evaluation.overall_score or 0.0)
        q_label = s.question.question_text[:90] if s.question else s.category
        if sc >= expected_target + 5:
            strong_answers.append(f"{q_label} ({sc:.1f}/100)")
        elif sc < expected_target:
            weak_answers.append(f"{q_label} ({sc:.1f}/100)")
        fb = s.evaluation.feedback or {}
        for mc in fb.get("missing_concepts") or []:
            if str(mc) not in missing_concepts:
                missing_concepts.append(str(mc))

    weaknesses = detect_mistake_patterns(sess_samples, settings)
    repeated_mistakes = [w.pattern_label for w in weaknesses]

    rec_topics = list(dict.fromkeys(weakest_skills + missing_concepts[:3] + (jd_skills[:2] if jd_used else [])))[:5]
    rec_cats = [c.category for c in cats if c.average_score < expected_target] or [SIMULATION_CATEGORY_MAP.get(sim_type, "Mixed")]
    rec_diff = "Easy" if overall_band == "Below Expected" else ("Hard" if overall_band == "Above Expected" else "Medium")

    now = datetime.now(timezone.utc)
    report = BenchmarkReportResponse(
        session_id=session_id,
        benchmark_profile=profile.profile_name,
        target_level=target_level,
        simulation_type=sim_type,
        benchmark_version=BENCHMARK_VERSION,
        jd_used=jd_used,
        overall_score=overall_score,
        benchmark_band=overall_band,
        evaluated_answers=evaluated_count,
        total_questions=sess.total_questions,
        evaluation_coverage_pct=coverage_pct,
        duration_minutes=sess.duration_minutes,
        dimension_comparisons=comparisons,
        strongest_relevant_skills=strongest_skills,
        weakest_relevant_skills=weakest_skills,
        skills_meeting_expectations=strongest_skills,
        skills_requiring_improvement=weakest_skills,
        strong_answers=strong_answers[:4],
        weak_answers=weak_answers[:4],
        repeated_mistakes=repeated_mistakes[:5],
        missing_concepts=missing_concepts[:6],
        improvement_priorities=(repeated_mistakes + weakest_skills)[:5],
        recommended_categories=rec_cats,
        recommended_difficulty=rec_diff,
        recommended_topics=rec_topics,
        recommended_next_simulation=sim_type if overall_band in {"Below Expected", "Approaching Expected"} else "Mixed Technical + HR Interview",
        created_at=now,
    )

    existing_rec = db.execute(
        select(SimulationBenchmarkRecord).where(SimulationBenchmarkRecord.session_id == session_id)
    ).scalar_one_or_none()
    if existing_rec is None:
        existing_rec = SimulationBenchmarkRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            candidate_session_id=owner,
            benchmark_profile=profile.profile_name,
            target_level=target_level,
            simulation_type=sim_type,
            benchmark_version=BENCHMARK_VERSION,
            overall_score=overall_score,
            benchmark_band=overall_band,
            evaluated_answers_count=evaluated_count,
            evaluation_coverage_pct=coverage_pct,
            dimension_comparisons=[d.model_dump(mode="json") for d in comparisons],
            report_payload=report.model_dump(mode="json"),
        )
        db.add(existing_rec)
    else:
        existing_rec.benchmark_profile = profile.profile_name
        existing_rec.target_level = target_level
        existing_rec.simulation_type = sim_type
        existing_rec.overall_score = overall_score
        existing_rec.benchmark_band = overall_band
        existing_rec.evaluated_answers_count = evaluated_count
        existing_rec.evaluation_coverage_pct = coverage_pct
        existing_rec.dimension_comparisons = [d.model_dump(mode="json") for d in comparisons]
        existing_rec.report_payload = report.model_dump(mode="json")

    db.commit()
    return report


def compare_benchmark_history(
    db: Session,
    previous_session_id: str,
    latest_session_id: str,
    settings: Settings,
    *,
    candidate_session_id: Optional[str] = None,
) -> HistoricalBenchmarkComparisonResponse:
    """Fairly compare two benchmarked sessions accounting for role, difficulty, type, and coverage."""
    prev_sess = _get_session_or_404(db, previous_session_id)
    lat_sess = _get_session_or_404(db, latest_session_id)
    _assert_session_ownership(prev_sess, candidate_session_id)
    _assert_session_ownership(lat_sess, candidate_session_id)

    prev_rep = generate_session_benchmark(db, previous_session_id, settings, candidate_session_id=candidate_session_id)
    lat_rep = generate_session_benchmark(db, latest_session_id, settings, candidate_session_id=candidate_session_id)

    warnings: list[str] = []
    if prev_rep.benchmark_profile != lat_rep.benchmark_profile:
        warnings.append(f"Different role profiles ({prev_rep.benchmark_profile} vs {lat_rep.benchmark_profile}).")
    if prev_sess.difficulty != lat_sess.difficulty:
        warnings.append(f"Different difficulty levels ({prev_sess.difficulty} vs {lat_sess.difficulty}).")
    if prev_rep.simulation_type != lat_rep.simulation_type:
        warnings.append(f"Different simulation types ({prev_rep.simulation_type} vs {lat_rep.simulation_type}).")
    if prev_rep.total_questions != lat_rep.total_questions:
        warnings.append(f"Different question counts ({prev_rep.total_questions} vs {lat_rep.total_questions}).")
    if prev_rep.overall_score is None or lat_rep.overall_score is None:
        warnings.append("Missing sufficient evaluation data in one or both sessions.")

    score_diff = (
        round(lat_rep.overall_score - prev_rep.overall_score, 2)
        if (prev_rep.overall_score is not None and lat_rep.overall_score is not None)
        else None
    )

    prev_dim_map = {d.dimension: d.candidate_score for d in prev_rep.dimension_comparisons}
    cat_improvements: dict[str, float] = {}
    for d in lat_rep.dimension_comparisons:
        ps = prev_dim_map.get(d.dimension)
        if ps is not None and d.candidate_score is not None:
            cat_improvements[d.dimension] = round(d.candidate_score - ps, 2)

    prev_weak = set(prev_rep.weakest_relevant_skills + prev_rep.repeated_mistakes)
    lat_weak = set(lat_rep.weakest_relevant_skills + lat_rep.repeated_mistakes)
    persistent = sorted(prev_weak & lat_weak)
    newly_improved = sorted(prev_weak & set(lat_rep.strongest_relevant_skills))

    comparable = (
        prev_rep.benchmark_profile == lat_rep.benchmark_profile
        and prev_sess.difficulty == lat_sess.difficulty
        and prev_rep.simulation_type == lat_rep.simulation_type
        and prev_rep.overall_score is not None
        and lat_rep.overall_score is not None
    )

    return HistoricalBenchmarkComparisonResponse(
        previous_session_id=previous_session_id,
        latest_session_id=latest_session_id,
        comparable=comparable,
        comparability_warnings=warnings,
        previous_score=prev_rep.overall_score,
        latest_score=lat_rep.overall_score,
        score_difference=score_diff,
        previous_band=prev_rep.benchmark_band,
        latest_band=lat_rep.benchmark_band,
        category_improvements=cat_improvements,
        persistent_weaknesses=persistent,
        newly_improved_skills=newly_improved,
    )
