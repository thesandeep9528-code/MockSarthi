"""Intelligent Interview Question Generation service (Phase 4)."""

import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import openai
from openai import OpenAI
from pydantic import ValidationError
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConfigurationError,
    DatabaseConnectionError,
    LLMServiceError,
    MockSarthiError,
    QuestionValidationError,
)
from backend.app.core.logging import get_logger
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.prompts.question_prompt import build_question_generation_prompts
from backend.app.schemas.job_description import JDExtractionProfile
from backend.app.schemas.question import (
    CodingProblemSpec,
    InterviewerGuidance,
    LLMGeneratedQuestion,
    LLMNonCodingQuestionSetOutput,
    LLMQuestionSetOutput,
    QuestionDetailView,
    QuestionGenerationRequest,
    QuestionSetResponse,
    QuestionSetSummaryResponse,
)
from backend.app.schemas.resume import CandidateProfile
from backend.app.services.embedding_service import cosine_similarity, generate_embeddings

logger = get_logger("services.question")


def _normalize_question_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()


def _token_jaccard(text_a: str, text_b: str) -> float:
    tokens_a = set(_normalize_question_text(text_a).split())
    tokens_b = set(_normalize_question_text(text_b).split())
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


def validate_question_request(
    request: QuestionGenerationRequest,
    settings: Settings,
) -> str:
    """Validate interview configuration parameters before calling OpenAI."""
    target_role = request.target_role.strip()
    if not target_role:
        raise QuestionValidationError("Target job role is required.")
    if len(target_role) > 200:
        raise QuestionValidationError("Target job role must be 200 characters or fewer.")

    if not (settings.min_question_count <= request.question_count <= settings.max_question_count):
        raise QuestionValidationError(
            f"Question count must be between {settings.min_question_count} "
            f"and {settings.max_question_count}."
        )

    if not (
        settings.min_interview_duration_minutes
        <= request.duration_minutes
        <= settings.max_interview_duration_minutes
    ):
        raise QuestionValidationError(
            f"Interview duration must be between {settings.min_interview_duration_minutes} "
            f"and {settings.max_interview_duration_minutes} minutes."
        )

    return target_role


def build_generation_context(
    candidate_profile: CandidateProfile,
    jd_record: Optional[JobDescriptionAnalysisRecord],
    request: QuestionGenerationRequest,
) -> tuple[dict[str, Any], Optional[dict[str, Any]], dict[str, Any]]:
    """Extract focused resume/JD context and compute a question distribution plan."""
    if request.category == "Project-Based" and not candidate_profile.projects:
        raise QuestionValidationError(
            "Project-Based interview requires at least one project in the selected resume."
        )

    candidate_skills = {
        "programming_languages": candidate_profile.skills.programming_languages,
        "frameworks": candidate_profile.skills.frameworks,
        "libraries": candidate_profile.skills.libraries,
        "databases": candidate_profile.skills.databases,
        "ai_ml_genai_skills": candidate_profile.skills.ai_ml_genai_skills,
        "developer_tools": candidate_profile.skills.developer_tools,
        "other_technical_skills": candidate_profile.skills.other_technical_skills,
    }
    candidate_projects = [
        {
            "project_name": p.project_name,
            "description": p.description,
            "technologies_used": p.technologies_used,
            "key_features": p.key_features,
            "stated_contribution": p.stated_contribution,
            "challenges_or_achievements": p.challenges_or_achievements,
        }
        for p in candidate_profile.projects
    ]
    candidate_experience = [
        {
            "company_name": e.company_name,
            "role": e.role,
            "duration": e.duration,
            "responsibilities": e.responsibilities,
        }
        for e in candidate_profile.experience
    ]

    candidate_context = {
        "skills": candidate_skills,
        "projects": candidate_projects,
        "experience": candidate_experience,
        "education": [e.model_dump() for e in candidate_profile.education],
    }

    jd_context: Optional[dict[str, Any]] = None
    if jd_record is not None and jd_record.extracted_jd_profile:
        jd_profile = JDExtractionProfile.model_validate(jd_record.extracted_jd_profile)
        jd_context = {
            "company_name": jd_record.company_name,
            "job_title": jd_record.job_title,
            "required_skills": jd_profile.required_skills.model_dump(),
            "preferred_skills": jd_profile.preferred_skills.model_dump(),
            "responsibilities": jd_profile.responsibilities.model_dump(),
            "matched_skills": [
                m.get("skill") for m in (jd_record.matched_requirements or []) if m.get("skill")
            ],
            "missing_or_weak_skills": [
                m.get("skill")
                for m in (jd_record.missing_or_weak_requirements or [])
                if m.get("skill")
            ],
        }

    avg_minutes = max(2, round(request.duration_minutes / max(1, request.question_count)))
    distribution_plan = {
        "mode": "resume_and_jd" if jd_context else "resume_only",
        "prioritize_jd_resume_overlap": jd_context is not None,
        "target_avg_minutes_per_question": avg_minutes,
        "adaptive_metadata_required": request.difficulty == "Adaptive",
        "resolved_initial_difficulty": "Medium" if request.difficulty == "Adaptive" else request.difficulty,
        "cognitive_mix_goal": "Mix Understanding, Applying, Analyzing, and Decision-Making questions.",
    }
    return candidate_context, jd_context, distribution_plan


def _call_openai_for_questions(
    system_prompt: str,
    user_prompt: str,
    category: str,
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> tuple[LLMQuestionSetOutput, dict[str, Optional[int]], float]:
    """Call OpenAI structured output with safe retry, token tracking, and latency tracking."""
    if client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to generate questions."
            )
        client = OpenAI(api_key=settings.openai_api_key)

    response_model = (
        LLMQuestionSetOutput if category == "Coding" else LLMNonCodingQuestionSetOutput
    )
    last_exc: Optional[Exception] = None
    start_time = time.perf_counter()
    completion = None

    for attempt in range(2):
        try:
            call_temp = min(1.0, max(settings.openai_temperature, 0.2) + (0.15 * attempt))
            completion = client.chat.completions.parse(
                model=settings.openai_model,
                temperature=call_temp,
                max_tokens=max(settings.openai_max_tokens, 8192),
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=response_model,
            )
            break
        except openai.LengthFinishReasonError as exc:
            last_exc = exc
            logger.warning("OpenAI question generation hit max_tokens limit (attempt %d).", attempt + 1)
            if attempt == 0:
                continue
            raise LLMServiceError(
                "Question generation was truncated by max_tokens. Reduce question count or increase OPENAI_MAX_TOKENS.",
                status_code=502,
            ) from exc
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            last_exc = exc
            logger.warning("Transient OpenAI connection error (attempt %d): %s", attempt + 1, exc.__class__.__name__)
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise LLMServiceError(
                "Unable to reach OpenAI API after retry. Please check your network and try again.",
                status_code=503,
            ) from exc
        except openai.RateLimitError as exc:
            logger.warning("OpenAI rate limit error during question generation.")
            raise LLMServiceError(
                "OpenAI rate limit exceeded. Please wait a moment and try again.",
                status_code=429,
            ) from exc
        except openai.AuthenticationError as exc:
            logger.error("OpenAI authentication error during question generation.")
            raise LLMServiceError(
                "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
                status_code=401,
            ) from exc
        except openai.APIStatusError as exc:
            logger.error("OpenAI API status error (%s) during question generation.", exc.status_code)
            raise LLMServiceError(
                f"OpenAI API returned an error (status {exc.status_code}).",
                status_code=502,
            ) from exc
        except Exception as exc:
            logger.error("Unexpected OpenAI error during question generation: %s", exc.__class__.__name__)
            raise LLMServiceError(
                "Unexpected error while generating interview questions.",
                status_code=502,
            ) from exc

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    if completion is None or not completion.choices:
        raise LLMServiceError("The AI model returned an empty response.", status_code=502) from last_exc

    choice = completion.choices[0]
    message = choice.message
    if getattr(message, "refusal", None):
        raise LLMServiceError("The AI model refused to generate interview questions.", status_code=422)
    if choice.finish_reason == "length":
        raise LLMServiceError(
            "Question generation was truncated by max_tokens. Reduce question count or increase OPENAI_MAX_TOKENS.",
            status_code=502,
        )

    parsed = getattr(message, "parsed", None)
    if parsed is None:
        raise LLMServiceError("The AI model returned an incomplete structured question set.", status_code=502)

    try:
        if category == "Coding":
            validated = LLMQuestionSetOutput.model_validate(parsed)
        else:
            non_coding = LLMNonCodingQuestionSetOutput.model_validate(parsed)
            validated = LLMQuestionSetOutput(
                distribution_rationale=non_coding.distribution_rationale,
                questions=[
                    LLMGeneratedQuestion(**q.model_dump(), coding_spec=None)
                    for q in non_coding.questions
                ],
            )
    except ValidationError as exc:
        logger.error("Question generation output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError("Generated questions failed schema validation.", status_code=502) from exc

    usage = getattr(completion, "usage", None)
    token_usage = {
        "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
        "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
        "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
    }
    return validated, token_usage, latency_ms


def validate_and_deduplicate_questions(
    questions: list[LLMGeneratedQuestion],
    category: str,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
    use_embedding_dedup: bool = True,
) -> list[LLMGeneratedQuestion]:
    """Filter malformed questions, enforce Coding specs, and remove near-duplicate questions."""
    valid_candidates: list[LLMGeneratedQuestion] = []

    for q in questions:
        text = q.question_text.strip()
        if len(text) < 15:
            logger.warning("Dropped overly short generated question.")
            continue

        if category == "Coding":
            spec = q.coding_spec
            if (
                spec is None
                or not spec.problem_statement.strip()
                or not spec.input_output_spec.strip()
                or not spec.constraints
                or not spec.example_test_cases
                or not spec.edge_cases
                or not spec.expected_concepts
            ):
                logger.warning("Dropped incomplete Coding question missing required coding_spec fields.")
                continue

        # Exact/lexical duplicate check against already accepted questions
        is_lexical_dup = any(
            _normalize_question_text(text) == _normalize_question_text(existing.question_text)
            or _token_jaccard(text, existing.question_text) >= 0.72
            for existing in valid_candidates
        )
        if is_lexical_dup:
            logger.info("Dropped lexical duplicate question.")
            continue

        valid_candidates.append(q)

    # Optional semantic duplicate check reusing Phase 3 embedding_service
    if (
        use_embedding_dedup
        and len(valid_candidates) > 1
        and (openai_client is not None or settings.is_openai_configured)
    ):
        try:
            texts = [q.question_text for q in valid_candidates]
            embeddings = generate_embeddings(texts, settings=settings, client=openai_client)
            deduped: list[LLMGeneratedQuestion] = []
            deduped_embeddings: list[list[float]] = []

            for q, emb in zip(valid_candidates, embeddings):
                if any(
                    cosine_similarity(emb, prev_emb) >= settings.question_duplicate_similarity_threshold
                    for prev_emb in deduped_embeddings
                ):
                    logger.info("Dropped semantic duplicate question via embedding similarity.")
                    continue
                deduped.append(q)
                deduped_embeddings.append(emb)
            valid_candidates = deduped
        except MockSarthiError as exc:
            logger.warning("Embedding duplicate check skipped (%s); keeping lexical dedup.", exc.message)

    return valid_candidates


def _to_question_set_response(
    record: QuestionSetRecord,
    include_guidance: bool = False,
) -> QuestionSetResponse:
    question_views = [
        QuestionDetailView(
            id=q.id,
            order_index=q.order_index,
            question_text=q.question_text,
            category=q.category,
            subcategory=q.subcategory,
            difficulty=q.difficulty,
            question_type=q.question_type,
            related_skill=q.related_skill,
            related_concept=q.related_concept,
            source_context=q.source_context,
            source_evidence=q.source_evidence,
            estimated_time_minutes=q.estimated_time_minutes,
            coding_spec=(
                CodingProblemSpec.model_validate(q.coding_spec) if q.coding_spec else None
            ),
            interviewer_guidance=(
                InterviewerGuidance.model_validate(q.interviewer_guidance)
                if include_guidance and q.interviewer_guidance
                else None
            ),
        )
        for q in record.questions
    ]

    return QuestionSetResponse(
        id=record.id,
        resume_id=record.resume_id,
        jd_analysis_id=record.jd_analysis_id,
        session_id=record.session_id,
        target_role=record.target_role,
        category=record.category,
        difficulty=record.difficulty,
        requested_question_count=record.requested_question_count,
        generated_question_count=len(question_views),
        duration_minutes=record.duration_minutes,
        generation_status=record.generation_status,
        llm_model=record.llm_model,
        total_tokens=record.total_tokens,
        latency_ms=record.latency_ms,
        created_at=record.created_at,
        completed_at=record.completed_at,
        error_message=record.error_message,
        distribution_rationale=record.distribution_rationale,
        questions=question_views,
    )


def generate_question_set(
    db: Session,
    settings: Settings,
    request: QuestionGenerationRequest,
    include_guidance: bool = False,
    openai_client: Optional[OpenAI] = None,
) -> QuestionSetResponse:
    """Validate config, generate personalized questions via OpenAI, validate quality, and persist."""
    target_role = validate_question_request(request, settings)

    try:
        resume_record = db.get(ResumeRecord, request.resume_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching resume_id=%s: %s", request.resume_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query resume from PostgreSQL.") from exc

    if resume_record is None:
        raise MockSarthiError("Selected resume was not found.", status_code=404)
    if resume_record.processing_status != "completed" or not resume_record.structured_profile:
        raise QuestionValidationError(
            "Selected resume has not completed AI analysis yet. Please analyze the resume first."
        )

    candidate_profile = CandidateProfile.model_validate(resume_record.structured_profile)

    jd_record: Optional[JobDescriptionAnalysisRecord] = None
    if request.jd_analysis_id:
        try:
            jd_record = db.get(JobDescriptionAnalysisRecord, request.jd_analysis_id)
        except SQLAlchemyError as exc:
            logger.error("Database error fetching jd_analysis_id=%s: %s", request.jd_analysis_id, exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to query JD analysis from PostgreSQL.") from exc

        if jd_record is None:
            raise MockSarthiError("Selected job description analysis was not found.", status_code=404)
        if jd_record.processing_status != "completed":
            raise QuestionValidationError(
                "Selected job description analysis has not completed successfully."
            )

    candidate_context, jd_context, distribution_plan = build_generation_context(
        candidate_profile=candidate_profile,
        jd_record=jd_record,
        request=request,
    )

    question_set_id = str(uuid.uuid4())
    record = QuestionSetRecord(
        id=question_set_id,
        resume_id=request.resume_id,
        jd_analysis_id=request.jd_analysis_id,
        session_id=request.session_id,
        target_role=target_role,
        category=request.category,
        difficulty=request.difficulty,
        requested_question_count=request.question_count,
        duration_minutes=request.duration_minutes,
        generation_config=distribution_plan,
        generation_status="processing",
        llm_model=settings.openai_model,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating question_set record: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to persist question set metadata to PostgreSQL.") from exc

    try:
        from backend.app.services.personalization_service import get_question_personalization_context

        personalization_ctx = get_question_personalization_context(
            db=db,
            candidate_session_id=request.candidate_session_id,
            target_role=target_role,
        )
    except Exception:
        personalization_ctx = None

    try:
        system_prompt, user_prompt = build_question_generation_prompts(
            category=request.category,
            difficulty=request.difficulty,
            target_role=target_role,
            question_count=request.question_count,
            duration_minutes=request.duration_minutes,
            candidate_context=candidate_context,
            jd_context=jd_context,
            distribution_plan=distribution_plan,
            personalization_context=personalization_ctx,
        )
        llm_output, token_usage, latency_ms = _call_openai_for_questions(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            category=request.category,
            settings=settings,
            client=openai_client,
        )
        validated_questions = validate_and_deduplicate_questions(
            questions=llm_output.questions,
            category=request.category,
            settings=settings,
            openai_client=openai_client,
        )
        if not validated_questions:
            raise LLMServiceError(
                "No valid interview questions passed quality validation. Please retry.",
                status_code=502,
            )

        for idx, q in enumerate(validated_questions[: request.question_count], start=1):
            q_record = GeneratedQuestionRecord(
                id=str(uuid.uuid4()),
                question_set_id=question_set_id,
                order_index=idx,
                question_text=q.question_text.strip(),
                category=request.category,
                subcategory=q.subcategory.strip(),
                difficulty=q.difficulty,
                question_type=q.question_type.strip(),
                related_skill=q.related_skill,
                related_concept=q.related_concept,
                source_context=q.source_context,
                source_evidence=q.source_evidence,
                estimated_time_minutes=q.estimated_time_minutes,
                coding_spec=q.coding_spec.model_dump() if q.coding_spec else None,
                interviewer_guidance=q.interviewer_guidance.model_dump(),
            )
            db.add(q_record)

        record.distribution_rationale = llm_output.distribution_rationale
        record.prompt_tokens = token_usage["prompt_tokens"]
        record.completion_tokens = token_usage["completion_tokens"]
        record.total_tokens = token_usage["total_tokens"]
        record.latency_ms = latency_ms
        record.generation_status = "completed"
        record.error_message = None
        record.completed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(record)
        logger.info(
            "Generated %d %s question(s) for question_set_id=%s (tokens=%s, latency_ms=%.1f)",
            len(record.questions),
            request.category,
            question_set_id,
            record.total_tokens,
            latency_ms,
        )
        return _to_question_set_response(record, include_guidance=include_guidance)
    except MockSarthiError as exc:
        record.generation_status = "failed"
        record.error_message = exc.message
        try:
            db.commit()
        except SQLAlchemyError:
            db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving questions for set=%s: %s", question_set_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to save generated questions to PostgreSQL.") from exc


def list_question_sets(
    db: Session,
    resume_id: Optional[str] = None,
    jd_analysis_id: Optional[str] = None,
    session_id: Optional[str] = None,
    limit: int = 25,
) -> list[QuestionSetSummaryResponse]:
    """List saved question sets ordered from newest to oldest."""
    stmt = (
        select(QuestionSetRecord)
        .order_by(desc(QuestionSetRecord.created_at))
        .limit(limit)
    )
    if resume_id:
        stmt = stmt.where(QuestionSetRecord.resume_id == resume_id)
    if jd_analysis_id:
        stmt = stmt.where(QuestionSetRecord.jd_analysis_id == jd_analysis_id)
    if session_id:
        stmt = stmt.where(QuestionSetRecord.session_id == session_id)

    try:
        records = db.execute(stmt).scalars().all()
    except SQLAlchemyError as exc:
        logger.error("Database error listing question sets: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query question sets from PostgreSQL.") from exc

    return [
        QuestionSetSummaryResponse(
            id=r.id,
            resume_id=r.resume_id,
            jd_analysis_id=r.jd_analysis_id,
            session_id=r.session_id,
            target_role=r.target_role,
            category=r.category,
            difficulty=r.difficulty,
            requested_question_count=r.requested_question_count,
            generated_question_count=len(r.questions),
            duration_minutes=r.duration_minutes,
            generation_status=r.generation_status,
            llm_model=r.llm_model,
            total_tokens=r.total_tokens,
            latency_ms=r.latency_ms,
            created_at=r.created_at,
            completed_at=r.completed_at,
        )
        for r in records
    ]


def get_question_set_by_id(
    db: Session,
    question_set_id: str,
    include_guidance: bool = False,
) -> QuestionSetResponse:
    """Retrieve a saved question set (hides internal interviewer guidance by default)."""
    try:
        record = db.get(QuestionSetRecord, question_set_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching question_set_id=%s: %s", question_set_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to fetch question set from PostgreSQL.") from exc

    if record is None:
        raise MockSarthiError("Question set not found.", status_code=404)

    return _to_question_set_response(record, include_guidance=include_guidance)


def generate_single_question_for_set(
    db: Session,
    settings: Settings,
    question_set_id: str,
    target_difficulty: str,
    focus_category: Optional[str] = None,
    existing_question_texts: Optional[list[str]] = None,
    openai_client: Optional[OpenAI] = None,
) -> GeneratedQuestionRecord:
    """Reuse Phase 4 generation pipeline to append one question at target_difficulty to a set."""
    qset = db.get(QuestionSetRecord, question_set_id)
    if qset is None:
        raise MockSarthiError("Question set not found.", status_code=404)

    resume_record = db.get(ResumeRecord, qset.resume_id)
    if resume_record is None or not resume_record.structured_profile:
        raise QuestionValidationError("Associated resume profile is unavailable.")

    jd_record = (
        db.get(JobDescriptionAnalysisRecord, qset.jd_analysis_id)
        if qset.jd_analysis_id
        else None
    )
    candidate_profile = CandidateProfile.model_validate(resume_record.structured_profile)

    req = QuestionGenerationRequest(
        resume_id=qset.resume_id,
        jd_analysis_id=qset.jd_analysis_id,
        target_role=qset.target_role,
        category=qset.category,  # type: ignore[arg-type]
        difficulty=target_difficulty,  # type: ignore[arg-type]
        question_count=1,
        duration_minutes=max(5, min(30, qset.duration_minutes)),
        session_id=qset.session_id,
    )
    candidate_context, jd_context, distribution_plan = build_generation_context(
        candidate_profile=candidate_profile,
        jd_record=jd_record,
        request=req,
    )
    if focus_category:
        distribution_plan["focus_topic_category"] = focus_category

    avoid_texts = list(existing_question_texts or [])
    if avoid_texts:
        distribution_plan["avoid_duplicate_questions"] = avoid_texts[-10:]

    system_prompt, user_prompt = build_question_generation_prompts(
        category=qset.category,
        difficulty=target_difficulty,
        target_role=qset.target_role,
        question_count=1,
        duration_minutes=req.duration_minutes,
        candidate_context=candidate_context,
        jd_context=jd_context,
        distribution_plan=distribution_plan,
    )
    llm_output, token_usage, latency_ms = _call_openai_for_questions(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        category=qset.category,
        settings=settings,
        client=openai_client,
    )
    validated = validate_and_deduplicate_questions(
        questions=llm_output.questions,
        category=qset.category,
        settings=settings,
        openai_client=openai_client,
    )
    if not validated:
        raise LLMServiceError(
            "Phase 4 failed to produce a valid adaptive follow-on question.",
            status_code=502,
        )

    candidate_q = validated[0]
    for prev_text in avoid_texts:
        if (
            _normalize_question_text(candidate_q.question_text) == _normalize_question_text(prev_text)
            or _token_jaccard(candidate_q.question_text, prev_text) >= 0.72
        ):
            raise LLMServiceError(
                "Generated adaptive question duplicated an existing question in the session.",
                status_code=502,
            )

    existing_max = max((q.order_index for q in qset.questions), default=0)
    new_record = GeneratedQuestionRecord(
        id=str(uuid.uuid4()),
        question_set_id=qset.id,
        order_index=existing_max + 1,
        question_text=candidate_q.question_text.strip(),
        category=qset.category,
        subcategory=candidate_q.subcategory.strip(),
        difficulty=target_difficulty,
        question_type=candidate_q.question_type.strip(),
        related_skill=candidate_q.related_skill or focus_category,
        related_concept=candidate_q.related_concept,
        source_context=candidate_q.source_context,
        source_evidence=candidate_q.source_evidence,
        estimated_time_minutes=candidate_q.estimated_time_minutes,
        coding_spec=candidate_q.coding_spec.model_dump() if candidate_q.coding_spec else None,
        interviewer_guidance=candidate_q.interviewer_guidance.model_dump(),
    )
    try:
        db.add(new_record)
        qset.total_tokens = (qset.total_tokens or 0) + (token_usage.get("total_tokens") or 0)
        qset.latency_ms = round((qset.latency_ms or 0.0) + latency_ms, 2)
        db.commit()
        db.refresh(new_record)
        logger.info(
            "Generated adaptive %s question id=%s for set=%s (category=%s, tokens=%s, latency_ms=%.1f)",
            target_difficulty,
            new_record.id,
            qset.id,
            focus_category or qset.category,
            token_usage.get("total_tokens"),
            latency_ms,
        )
        return new_record
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error saving adaptive question: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to save generated adaptive question.") from exc
