"""Job Description Intelligence, Hybrid Matching, Scoring, and Gap Analysis service."""

import hashlib
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Optional, Type, TypeVar

import openai
from openai import OpenAI
from pydantic import BaseModel, ValidationError
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConfigurationError,
    DatabaseConnectionError,
    JDValidationError,
    LLMServiceError,
    MockSarthiError,
)
from backend.app.core.logging import get_logger
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.resume import ResumeRecord
from backend.app.prompts.jd_prompt import (
    JD_EXTRACTION_SYSTEM_PROMPT,
    JD_MATCHING_REASONING_SYSTEM_PROMPT,
    build_jd_extraction_user_prompt,
    build_jd_matching_reasoning_user_prompt,
)
from backend.app.schemas.job_description import (
    EducationAlignment,
    ExperienceAlignment,
    JDAnalysisResponse,
    JDAnalysisSummaryResponse,
    JDAnalyzeRequest,
    JDExtractionProfile,
    LLMMatchingReasoningOutput,
    PreparationReport,
    ProjectRelevanceItem,
    ScoringBreakdown,
    SkillMatchItem,
)
from backend.app.schemas.resume import CandidateProfile
from backend.app.services.embedding_service import (
    find_best_semantic_match,
    generate_embeddings,
)

logger = get_logger("services.jd")

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def _normalize_skill_token(text: str) -> str:
    """Normalize skill names for exact comparison (e.g., 'Node.js' -> 'nodejs')."""
    return re.sub(r"[^a-z0-9+#]", "", text.lower().strip())


def compute_jd_sha256(company_name: str, job_title: str, jd_text: str) -> str:
    """Compute a deterministic SHA-256 hash for caching identical JD submissions."""
    normalized = f"{company_name.strip().lower()}||{job_title.strip().lower()}||{jd_text.strip()}"
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def validate_jd_input(request: JDAnalyzeRequest, settings: Settings) -> tuple[str, str, str]:
    """Validate JD text, company name, and job title."""
    company = request.company_name.strip()
    title = request.job_title.strip()
    jd_text = request.jd_text.strip()

    if not company:
        raise JDValidationError("Company name is required.")
    if not title:
        raise JDValidationError("Job title is required.")
    if not jd_text:
        raise JDValidationError("Job description text cannot be empty.")
    if len(jd_text) < settings.min_jd_text_chars:
        raise JDValidationError(
            f"Job description is too short (minimum {settings.min_jd_text_chars} characters)."
        )
    if len(jd_text) > settings.max_jd_text_chars:
        raise JDValidationError(
            f"Job description exceeds maximum length of {settings.max_jd_text_chars} characters."
        )
    return company, title, jd_text


def _call_openai_structured(
    system_prompt: str,
    user_prompt: str,
    response_schema: Type[SchemaT],
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> SchemaT:
    """Execute a structured OpenAI chat completion with full error and schema validation."""
    if client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to enable JD analysis."
            )
        client = OpenAI(api_key=settings.openai_api_key)

    try:
        completion = client.chat.completions.parse(
            model=settings.openai_model,
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format=response_schema,
        )
    except openai.RateLimitError as exc:
        logger.warning("OpenAI rate limit error during JD analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI rate limit exceeded. Please wait a moment and try again.",
            status_code=429,
        ) from exc
    except openai.AuthenticationError as exc:
        logger.error("OpenAI authentication error during JD analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
            status_code=401,
        ) from exc
    except (openai.APIConnectionError, openai.APITimeoutError) as exc:
        logger.error("OpenAI connection error during JD analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unable to reach the OpenAI API. Please check your network and try again.",
            status_code=503,
        ) from exc
    except openai.APIStatusError as exc:
        logger.error("OpenAI API status error (%s) during JD analysis", exc.status_code)
        raise LLMServiceError(
            f"OpenAI API returned an error (status {exc.status_code}).",
            status_code=502,
        ) from exc
    except Exception as exc:
        logger.error("Unexpected OpenAI error during JD analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unexpected error while communicating with the AI model.",
            status_code=502,
        ) from exc

    if not completion.choices:
        raise LLMServiceError("The AI model returned an empty response.", status_code=502)

    choice = completion.choices[0]
    message = choice.message

    if getattr(message, "refusal", None):
        raise LLMServiceError("The AI model refused to process this job description.", status_code=422)

    if choice.finish_reason == "length":
        raise LLMServiceError(
            "The AI response was truncated due to max_tokens limit. Increase OPENAI_MAX_TOKENS and retry.",
            status_code=502,
        )

    parsed = getattr(message, "parsed", None)
    if parsed is None:
        raise LLMServiceError(
            "The AI model returned an incomplete or malformed structured response.",
            status_code=502,
        )

    try:
        return response_schema.model_validate(parsed)
    except ValidationError as exc:
        logger.error("JD structured output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError("The AI model output failed schema validation.", status_code=502) from exc


def extract_jd_profile_with_openai(
    company_name: str,
    job_title: str,
    jd_text: str,
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> JDExtractionProfile:
    """Extract a structured JDExtractionProfile from raw job description text."""
    user_prompt = build_jd_extraction_user_prompt(company_name, job_title, jd_text)
    return _call_openai_structured(
        system_prompt=JD_EXTRACTION_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=JDExtractionProfile,
        settings=settings,
        client=client,
    )


def _collect_jd_skill_items(jd_profile: JDExtractionProfile) -> list[dict[str, str]]:
    """Flatten required and preferred JD skills while preserving category and requirement type."""
    seen: set[tuple[str, str]] = set()
    items: list[dict[str, str]] = []

    required_groups = [
        ("programming_languages", jd_profile.required_skills.programming_languages),
        ("frameworks", jd_profile.required_skills.frameworks),
        ("libraries", jd_profile.required_skills.libraries),
        ("databases", jd_profile.required_skills.databases),
        ("ai_ml_genai_technologies", jd_profile.required_skills.ai_ml_genai_technologies),
        ("developer_tools", jd_profile.required_skills.developer_tools),
        ("other_technical_requirements", jd_profile.required_skills.other_technical_requirements),
    ]
    preferred_groups = [
        ("optional_technical_skills", jd_profile.preferred_skills.optional_technical_skills),
        ("preferred_tools", jd_profile.preferred_skills.preferred_tools),
        ("additional_qualifications", jd_profile.preferred_skills.additional_qualifications),
    ]

    for req_type, groups in [("required", required_groups), ("preferred", preferred_groups)]:
        for category, skill_list in groups:
            for skill in skill_list:
                cleaned = skill.strip()
                norm = _normalize_skill_token(cleaned)
                if not cleaned or not norm:
                    continue
                if (req_type, norm) in seen:
                    continue
                seen.add((req_type, norm))
                items.append({"skill": cleaned, "category": category, "requirement_type": req_type})
    return items


def _collect_candidate_evidence_items(profile: CandidateProfile) -> tuple[dict[str, str], list[str]]:
    """Build normalized exact-lookup map and semantic evidence strings from CandidateProfile."""
    exact_map: dict[str, str] = {}
    semantic_items: list[str] = []

    skill_lists = [
        profile.skills.programming_languages,
        profile.skills.frameworks,
        profile.skills.libraries,
        profile.skills.databases,
        profile.skills.ai_ml_genai_skills,
        profile.skills.developer_tools,
        profile.skills.other_technical_skills,
    ]
    for lst in skill_lists:
        for item in lst:
            norm = _normalize_skill_token(item)
            if norm and norm not in exact_map:
                exact_map[norm] = item
            if item.strip() and item.strip() not in semantic_items:
                semantic_items.append(item.strip())

    for proj in profile.projects:
        for tech in proj.technologies_used:
            norm = _normalize_skill_token(tech)
            if norm and norm not in exact_map:
                exact_map[norm] = f"{tech} (in project: {proj.project_name})"
        proj_summary = f"Project {proj.project_name}: {proj.description or ''} {' '.join(proj.technologies_used)}".strip()
        if proj_summary:
            semantic_items.append(proj_summary)

    for exp in profile.experience:
        exp_summary = f"{exp.role or ''} at {exp.company_name or ''}: {' '.join(exp.responsibilities)}".strip()
        if exp_summary:
            semantic_items.append(exp_summary)

    return exact_map, semantic_items


def compute_preliminary_skill_signals(
    candidate_profile: CandidateProfile,
    jd_profile: JDExtractionProfile,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> list[dict[str, Any]]:
    """Run exact matching and batched OpenAI embedding cosine similarity for JD skills."""
    jd_skills = _collect_jd_skill_items(jd_profile)
    if not jd_skills:
        return []

    exact_map, semantic_evidence = _collect_candidate_evidence_items(candidate_profile)
    signals: list[dict[str, Any]] = []
    unmatched_indices: list[int] = []
    unmatched_texts: list[str] = []

    for idx, item in enumerate(jd_skills):
        norm = _normalize_skill_token(item["skill"])
        if norm in exact_map:
            signals.append(
                {
                    **item,
                    "match_type": "exact",
                    "similarity_score": 1.0,
                    "matched_resume_item": exact_map[norm],
                }
            )
        else:
            signals.append(
                {
                    **item,
                    "match_type": "missing",
                    "similarity_score": 0.0,
                    "matched_resume_item": None,
                }
            )
            unmatched_indices.append(idx)
            unmatched_texts.append(item["skill"])

    if unmatched_texts and semantic_evidence:
        combined_inputs = unmatched_texts + semantic_evidence
        embeddings = generate_embeddings(combined_inputs, settings=settings, client=openai_client)
        query_embeddings = embeddings[: len(unmatched_texts)]
        evidence_embeddings = embeddings[len(unmatched_texts) :]

        for list_pos, signal_idx in enumerate(unmatched_indices):
            sem_res = find_best_semantic_match(
                query_embedding=query_embeddings[list_pos],
                candidate_items=semantic_evidence,
                candidate_embeddings=evidence_embeddings,
                strong_threshold=settings.jd_semantic_similarity_threshold,
                weak_threshold=settings.jd_weak_similarity_threshold,
            )
            signals[signal_idx]["match_type"] = sem_res.match_type
            signals[signal_idx]["similarity_score"] = sem_res.similarity_score
            signals[signal_idx]["matched_resume_item"] = sem_res.matched_item

    return signals


def reason_jd_match_with_openai(
    candidate_profile: CandidateProfile,
    jd_profile: JDExtractionProfile,
    preliminary_signals: list[dict[str, Any]],
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> LLMMatchingReasoningOutput:
    """Use OpenAI structured output to interpret resume evidence and generate gap analysis."""
    user_prompt = build_jd_matching_reasoning_user_prompt(
        candidate_profile=candidate_profile.model_dump(),
        jd_profile=jd_profile.model_dump(),
        preliminary_skill_signals=preliminary_signals,
    )
    return _call_openai_structured(
        system_prompt=JD_MATCHING_REASONING_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_schema=LLMMatchingReasoningOutput,
        settings=settings,
        client=client,
    )


def _skill_credit(match_type: str, evidence_status: str) -> float:
    """Deterministic credit in [0.0, 1.0] preventing weak-similarity inflation."""
    if evidence_status == "demonstrated":
        if match_type == "exact":
            return 1.0
        if match_type == "semantic":
            return 0.85
        if match_type == "weak_semantic":
            return 0.45
        return 0.70  # Demonstrated in resume narrative even if phrasing differed
    if evidence_status == "mentioned_not_demonstrated":
        if match_type in {"exact", "semantic"}:
            return 0.50
        return 0.25
    if evidence_status == "learning_or_interest":
        return 0.25
    return 0.0


def build_skill_matches_and_score(
    preliminary_signals: list[dict[str, Any]],
    reasoning: LLMMatchingReasoningOutput,
    settings: Settings,
) -> tuple[list[SkillMatchItem], list[SkillMatchItem], ScoringBreakdown]:
    """Combine hybrid signals and LLM reasoning into deterministic, transparent scoring."""
    assessment_map = {
        _normalize_skill_token(a.skill): a for a in reasoning.skill_assessments
    }

    matched: list[SkillMatchItem] = []
    missing_or_weak: list[SkillMatchItem] = []
    required_credits: list[float] = []
    preferred_credits: list[float] = []

    for sig in preliminary_signals:
        norm = _normalize_skill_token(sig["skill"])
        assessment = assessment_map.get(norm)
        evidence_status = assessment.evidence_status if assessment else (
            "mentioned_not_demonstrated" if sig["match_type"] in {"exact", "semantic"} else "missing"
        )
        evidence_detail = (
            assessment.evidence_detail
            if assessment
            else (
                f"Matched via {sig['match_type']} similarity ({sig['similarity_score']:.2f})."
                if sig["matched_resume_item"]
                else "No supporting evidence found in resume."
            )
        )

        item = SkillMatchItem(
            skill=sig["skill"],
            category=sig["category"],
            requirement_type=sig["requirement_type"],
            match_type=sig["match_type"],
            similarity_score=sig["similarity_score"],
            matched_resume_item=sig["matched_resume_item"],
            evidence_status=evidence_status,
            evidence_detail=evidence_detail,
        )

        credit = _skill_credit(item.match_type, item.evidence_status)
        if item.requirement_type == "required":
            required_credits.append(credit)
        else:
            preferred_credits.append(credit)

        if item.evidence_status == "demonstrated" and item.match_type != "weak_semantic":
            matched.append(item)
        elif item.evidence_status == "mentioned_not_demonstrated" and item.match_type == "exact":
            matched.append(item)
        else:
            missing_or_weak.append(item)

    notes: list[str] = []
    if required_credits:
        req_score = round((sum(required_credits) / len(required_credits)) * 100.0, 2)
    else:
        req_score = 50.0
        notes.append("JD did not list explicit required skills (neutral 50/100 assigned).")

    if preferred_credits:
        pref_score = round((sum(preferred_credits) / len(preferred_credits)) * 100.0, 2)
    else:
        pref_score = 50.0
        notes.append("JD did not list preferred skills (neutral 50/100 assigned).")

    if reasoning.project_relevance:
        top_scores = sorted(
            (p.relevance_score for p in reasoning.project_relevance), reverse=True
        )[:2]
        proj_score = round((sum(top_scores) / len(top_scores)) * 100.0, 2)
    else:
        proj_score = 0.0
        notes.append("No saved projects in resume to evaluate project relevance.")

    if reasoning.experience_alignment.alignment_status == "not_specified":
        exp_score = 50.0
        notes.append("JD did not specify experience requirements (neutral 50/100 assigned).")
    else:
        exp_score = round(reasoning.experience_alignment.alignment_score * 100.0, 2)

    if reasoning.education_alignment.alignment_status == "not_specified":
        edu_score = 50.0
        notes.append("JD did not specify education criteria (neutral 50/100 assigned).")
    else:
        edu_score = round(reasoning.education_alignment.alignment_score * 100.0, 2)

    weights = {
        "required_skills": settings.weight_required_skills,
        "preferred_skills": settings.weight_preferred_skills,
        "project_relevance": settings.weight_project_relevance,
        "experience_alignment": settings.weight_experience_alignment,
        "education_qualifications": settings.weight_education_qualifications,
    }
    weight_sum = sum(weights.values()) or 1.0
    total_score = round(
        (
            req_score * weights["required_skills"]
            + pref_score * weights["preferred_skills"]
            + proj_score * weights["project_relevance"]
            + exp_score * weights["experience_alignment"]
            + edu_score * weights["education_qualifications"]
        )
        / weight_sum,
        2,
    )

    methodology_note = (
        "Hybrid score combining exact matching, OpenAI embedding cosine similarity, "
        "and LLM evidence verification. This is a preparation-readiness signal, "
        "not a hiring probability. " + " ".join(notes)
    ).strip()

    breakdown = ScoringBreakdown(
        required_skills_score=req_score,
        preferred_skills_score=pref_score,
        project_relevance_score=proj_score,
        experience_alignment_score=exp_score,
        education_qualifications_score=edu_score,
        weights=weights,
        total_score=total_score,
        methodology_note=methodology_note,
    )
    return matched, missing_or_weak, breakdown


def _to_jd_analysis_response(
    record: JobDescriptionAnalysisRecord,
    reused_cached_analysis: bool = False,
) -> JDAnalysisResponse:
    return JDAnalysisResponse(
        id=record.id,
        resume_id=record.resume_id,
        session_id=record.session_id,
        company_name=record.company_name,
        job_title=record.job_title,
        match_score=record.match_score,
        processing_status=record.processing_status,
        llm_model=record.llm_model,
        embedding_model=record.embedding_model,
        created_at=record.created_at,
        processed_at=record.processed_at,
        error_message=record.error_message,
        reused_cached_analysis=reused_cached_analysis,
        extracted_jd_profile=(
            JDExtractionProfile.model_validate(record.extracted_jd_profile)
            if record.extracted_jd_profile
            else None
        ),
        scoring_breakdown=(
            ScoringBreakdown.model_validate(record.scoring_breakdown)
            if record.scoring_breakdown
            else None
        ),
        matched_requirements=[
            SkillMatchItem.model_validate(item) for item in (record.matched_requirements or [])
        ],
        missing_or_weak_requirements=[
            SkillMatchItem.model_validate(item)
            for item in (record.missing_or_weak_requirements or [])
        ],
        project_relevance=[
            ProjectRelevanceItem.model_validate(item) for item in (record.project_relevance or [])
        ],
        experience_alignment=(
            ExperienceAlignment.model_validate(record.experience_alignment)
            if record.experience_alignment
            else None
        ),
        education_alignment=(
            EducationAlignment.model_validate(record.education_alignment)
            if record.education_alignment
            else None
        ),
        preparation_report=(
            PreparationReport.model_validate(record.preparation_report)
            if record.preparation_report
            else None
        ),
    )


def _find_cached_jd_analysis(
    db: Session,
    resume_id: str,
    jd_sha256: str,
) -> Optional[JobDescriptionAnalysisRecord]:
    stmt = (
        select(JobDescriptionAnalysisRecord)
        .where(
            JobDescriptionAnalysisRecord.resume_id == resume_id,
            JobDescriptionAnalysisRecord.jd_sha256 == jd_sha256,
            JobDescriptionAnalysisRecord.processing_status == "completed",
        )
        .order_by(desc(JobDescriptionAnalysisRecord.processed_at))
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def analyze_job_description(
    db: Session,
    settings: Settings,
    request: JDAnalyzeRequest,
    openai_client: Optional[OpenAI] = None,
) -> JDAnalysisResponse:
    """Validate JD, run extraction + hybrid matching + scoring, and persist to PostgreSQL."""
    company, title, jd_text = validate_jd_input(request, settings)

    try:
        resume_record = db.get(ResumeRecord, request.resume_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching resume_id=%s: %s", request.resume_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query resume from PostgreSQL.") from exc

    if resume_record is None:
        raise MockSarthiError("Selected resume was not found.", status_code=404)
    if resume_record.processing_status != "completed" or not resume_record.structured_profile:
        raise JDValidationError(
            "Selected resume has not completed AI analysis yet. Please analyze the resume first."
        )

    candidate_profile = CandidateProfile.model_validate(resume_record.structured_profile)
    jd_sha256 = compute_jd_sha256(company, title, jd_text)

    if not request.force_reanalyze:
        cached = _find_cached_jd_analysis(db, request.resume_id, jd_sha256)
        if cached is not None:
            logger.info("Reused cached JD analysis id=%s for resume_id=%s", cached.id, request.resume_id)
            return _to_jd_analysis_response(cached, reused_cached_analysis=True)

    analysis_id = str(uuid.uuid4())
    record = JobDescriptionAnalysisRecord(
        id=analysis_id,
        resume_id=request.resume_id,
        session_id=request.session_id,
        company_name=company,
        job_title=title,
        raw_jd_text=jd_text,
        jd_sha256=jd_sha256,
        processing_status="processing",
        llm_model=settings.openai_model,
        embedding_model=settings.openai_embedding_model,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating JD analysis record: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to persist JD analysis metadata to PostgreSQL.") from exc

    try:
        jd_profile = extract_jd_profile_with_openai(
            company_name=company,
            job_title=title,
            jd_text=jd_text,
            settings=settings,
            client=openai_client,
        )
        preliminary_signals = compute_preliminary_skill_signals(
            candidate_profile=candidate_profile,
            jd_profile=jd_profile,
            settings=settings,
            openai_client=openai_client,
        )
        reasoning = reason_jd_match_with_openai(
            candidate_profile=candidate_profile,
            jd_profile=jd_profile,
            preliminary_signals=preliminary_signals,
            settings=settings,
            client=openai_client,
        )
        matched, missing_or_weak, breakdown = build_skill_matches_and_score(
            preliminary_signals=preliminary_signals,
            reasoning=reasoning,
            settings=settings,
        )

        record.extracted_jd_profile = jd_profile.model_dump()
        record.match_score = breakdown.total_score
        record.scoring_breakdown = breakdown.model_dump()
        record.matched_requirements = [m.model_dump() for m in matched]
        record.missing_or_weak_requirements = [m.model_dump() for m in missing_or_weak]
        record.project_relevance = [p.model_dump() for p in reasoning.project_relevance]
        record.experience_alignment = reasoning.experience_alignment.model_dump()
        record.education_alignment = reasoning.education_alignment.model_dump()
        record.preparation_report = reasoning.preparation_report.model_dump()
        record.processing_status = "completed"
        record.error_message = None
        record.processed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(record)
        logger.info("Completed JD analysis id=%s (score=%.2f)", analysis_id, breakdown.total_score)
        return _to_jd_analysis_response(record, reused_cached_analysis=False)
    except MockSarthiError as exc:
        record.processing_status = "failed"
        record.error_message = exc.message
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving JD analysis id=%s: %s", analysis_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to save JD analysis results to PostgreSQL.") from exc


def list_jd_analyses(
    db: Session,
    resume_id: Optional[str] = None,
    session_id: Optional[str] = None,
    limit: int = 25,
) -> list[JDAnalysisSummaryResponse]:
    """List saved JD analyses ordered from newest to oldest."""
    stmt = (
        select(JobDescriptionAnalysisRecord)
        .order_by(desc(JobDescriptionAnalysisRecord.created_at))
        .limit(limit)
    )
    if resume_id:
        stmt = stmt.where(JobDescriptionAnalysisRecord.resume_id == resume_id)
    if session_id:
        stmt = stmt.where(JobDescriptionAnalysisRecord.session_id == session_id)

    try:
        records = db.execute(stmt).scalars().all()
    except SQLAlchemyError as exc:
        logger.error("Database error listing JD analyses: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query JD analyses from PostgreSQL.") from exc

    return [
        JDAnalysisSummaryResponse(
            id=r.id,
            resume_id=r.resume_id,
            session_id=r.session_id,
            company_name=r.company_name,
            job_title=r.job_title,
            match_score=r.match_score,
            processing_status=r.processing_status,
            llm_model=r.llm_model,
            embedding_model=r.embedding_model,
            created_at=r.created_at,
            processed_at=r.processed_at,
        )
        for r in records
    ]


def get_jd_analysis_by_id(db: Session, analysis_id: str) -> JDAnalysisResponse:
    """Retrieve a single JD analysis record by ID."""
    try:
        record = db.get(JobDescriptionAnalysisRecord, analysis_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching jd_analysis_id=%s: %s", analysis_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to fetch JD analysis from PostgreSQL.") from exc

    if record is None:
        raise MockSarthiError("Job description analysis not found.", status_code=404)

    return _to_jd_analysis_response(record)
