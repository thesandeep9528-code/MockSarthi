"""Intelligent Contextual Follow-up Engine (Phase 8)."""

import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

import openai
from openai import OpenAI
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import (
    ConfigurationError,
    DatabaseConnectionError,
    LLMServiceError,
    MockSarthiError,
)
from backend.app.core.logging import get_logger
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.followup import FollowUpAnswerRecord, FollowUpQuestionRecord
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.models.resume import ResumeRecord
from backend.app.prompts.followup_prompt import (
    FOLLOWUP_SYSTEM_PROMPT,
    build_followup_user_prompt,
)
from backend.app.schemas.followup import (
    FollowUpCandidateView,
    FollowUpDecisionResult,
    FollowUpDifficulty,
    LLMFollowUpDecisionOutput,
)
from backend.app.schemas.job_description import JDExtractionProfile
from backend.app.schemas.resume import CandidateProfile
from backend.app.services.adaptive_difficulty_service import (
    get_category_difficulties,
    resolve_category_key,
)
from backend.app.services.embedding_service import cosine_similarity, generate_embeddings
from backend.app.services.interview.conversation_manager import build_bounded_llm_context
from backend.app.services.interview.question_sequencer import get_ordered_questions

logger = get_logger("services.followup")


def _normalize_text(text: str) -> str:
    return re.sub(r"[^a-z0-9\s]", "", text.lower()).strip()


def _token_jaccard(text_a: str, text_b: str) -> float:
    a = set(_normalize_text(text_a).split())
    b = set(_normalize_text(text_b).split())
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _remaining_minutes(session_record: InterviewSessionRecord) -> float:
    if not session_record.started_at:
        return float(session_record.duration_minutes)
    started = session_record.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=timezone.utc)
    elapsed_min = (datetime.now(timezone.utc) - started).total_seconds() / 60.0
    return max(0.0, float(session_record.duration_minutes) - elapsed_min)


def _resolve_target_difficulty(
    db: Session,
    session_record: InterviewSessionRecord,
    original_question: GeneratedQuestionRecord,
    settings: Settings,
) -> FollowUpDifficulty:
    """Use Phase 7 category difficulty in Adaptive mode; preserve fixed difficulty otherwise."""
    if session_record.difficulty in {"Easy", "Medium", "Hard"}:
        return session_record.difficulty  # type: ignore[return-value]

    if session_record.difficulty == "Adaptive":
        cat_key = resolve_category_key(original_question)
        states = get_category_difficulties(db, session_record.id)
        for st in states:
            if st.category == cat_key:
                return st.current_difficulty
        if original_question.difficulty in {"Easy", "Medium", "Hard"}:
            return original_question.difficulty  # type: ignore[return-value]
        if settings.adaptive_initial_difficulty in {"Easy", "Medium", "Hard"}:
            return settings.adaptive_initial_difficulty  # type: ignore[return-value]

    return "Medium"


def _is_duplicate_question(
    candidate_text: str,
    previous_questions: list[str],
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> bool:
    """Check lexical and optional semantic similarity against all prior questions."""
    norm_cand = _normalize_text(candidate_text)
    for prev in previous_questions:
        if norm_cand == _normalize_text(prev) or _token_jaccard(candidate_text, prev) >= 0.72:
            return True

    if previous_questions and (openai_client is not None or settings.is_openai_configured):
        try:
            embs = generate_embeddings(
                [candidate_text] + previous_questions[-10:],
                settings=settings,
                client=openai_client,
            )
            if len(embs) > 1:
                cand_emb = embs[0]
                if any(
                    cosine_similarity(cand_emb, prev_emb)
                    >= settings.followup_duplicate_similarity_threshold
                    for prev_emb in embs[1:]
                ):
                    return True
        except MockSarthiError as exc:
            logger.warning("Semantic duplicate check skipped for follow-up: %s", exc.message)

    return False


def _call_openai_for_followup(
    system_prompt: str,
    user_prompt: str,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> tuple[LLMFollowUpDecisionOutput, dict[str, Optional[int]], float]:
    """Call OpenAI structured output with bounded retry, token, and latency tracking."""
    if openai_client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env for follow-ups."
            )
        openai_client = OpenAI(api_key=settings.openai_api_key)

    start_time = time.perf_counter()
    completion = None

    for attempt in range(2):
        try:
            completion = openai_client.chat.completions.parse(
                model=settings.openai_model,
                temperature=settings.followup_temperature,
                max_tokens=settings.followup_max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=LLMFollowUpDecisionOutput,
            )
            break
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            logger.warning(
                "Transient OpenAI error in follow-up generation (attempt %d): %s",
                attempt + 1,
                exc.__class__.__name__,
            )
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise LLMServiceError(
                "Unable to reach OpenAI API for follow-up generation.",
                status_code=503,
            ) from exc
        except openai.RateLimitError as exc:
            logger.warning("OpenAI rate limit error in follow-up generation.")
            raise LLMServiceError("OpenAI rate limit exceeded during follow-up generation.", status_code=429) from exc
        except openai.AuthenticationError as exc:
            logger.error("OpenAI authentication error in follow-up generation.")
            raise LLMServiceError("OpenAI authentication failed.", status_code=401) from exc
        except openai.LengthFinishReasonError as exc:
            logger.warning("Follow-up generation hit max_tokens limit.")
            raise LLMServiceError("Follow-up generation truncated by token limit.", status_code=502) from exc
        except openai.APIStatusError as exc:
            logger.error("OpenAI API status error (%s) in follow-up generation.", exc.status_code)
            raise LLMServiceError(f"OpenAI API returned status {exc.status_code}.", status_code=502) from exc
        except Exception as exc:
            logger.error("Unexpected OpenAI error in follow-up generation: %s", exc.__class__.__name__)
            raise LLMServiceError("Unexpected error generating follow-up question.", status_code=502) from exc

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    if completion is None or not completion.choices:
        raise LLMServiceError("AI model returned an empty follow-up response.", status_code=502)

    choice = completion.choices[0]
    msg = choice.message
    if getattr(msg, "refusal", None):
        raise LLMServiceError("AI model refused follow-up generation.", status_code=422)

    parsed = getattr(msg, "parsed", None)
    if parsed is None:
        raise LLMServiceError("AI model returned an incomplete follow-up response.", status_code=502)

    try:
        validated = LLMFollowUpDecisionOutput.model_validate(parsed)
    except ValidationError as exc:
        logger.error("Follow-up output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError("Follow-up output failed schema validation.", status_code=502) from exc

    usage = getattr(completion, "usage", None)
    token_usage = {
        "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
        "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
        "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
    }
    return validated, token_usage, latency_ms


def get_active_issued_followup(
    db: Session,
    session_id: str,
) -> Optional[FollowUpQuestionRecord]:
    """Return the currently active unanswered follow-up question for a session, if any."""
    stmt = (
        select(FollowUpQuestionRecord)
        .where(
            FollowUpQuestionRecord.session_id == session_id,
            FollowUpQuestionRecord.generation_status == "issued",
        )
        .order_by(FollowUpQuestionRecord.created_at.desc())
        .limit(1)
    )
    rec = db.execute(stmt).scalar_one_or_none()
    if rec is None:
        return None

    ans_stmt = select(FollowUpAnswerRecord.id).where(
        FollowUpAnswerRecord.session_id == session_id,
        FollowUpAnswerRecord.followup_id == rec.id,
    )
    if db.execute(ans_stmt).scalar_one_or_none() is not None:
        return None
    return rec


def to_followup_candidate_view(
    record: FollowUpQuestionRecord,
) -> FollowUpCandidateView:
    """Convert ORM follow-up to candidate-safe view (omits internal reason/focus)."""
    return FollowUpCandidateView(
        id=record.id,
        session_id=record.session_id,
        parent_question_id=record.parent_question_id,
        followup_type=record.followup_type,
        question_text=record.question_text,
        target_concept=record.target_concept,
        difficulty=record.difficulty,
        followup_depth=record.followup_depth,
        estimated_time_minutes=record.estimated_time_minutes,
        generation_status=record.generation_status,
        created_at=record.created_at,
    )


def decide_and_generate_followup(
    db: Session,
    session_record: InterviewSessionRecord,
    original_question: GeneratedQuestionRecord,
    answer_text: str,
    settings: Settings,
    related_answer_id: Optional[str] = None,
    parent_followup: Optional[FollowUpQuestionRecord] = None,
    persist_if_generated: bool = True,
    include_internal: bool = False,
    openai_client: Optional[OpenAI] = None,
) -> FollowUpDecisionResult:
    """Evaluate limits, call OpenAI with bounded context, validate, and optionally persist."""
    target_diff = _resolve_target_difficulty(db, session_record, original_question, settings)
    next_depth = (parent_followup.followup_depth + 1) if parent_followup else 1

    # 1. Deterministic limit & budget checks (no wasted LLM calls)
    session_followup_count = int(
        db.execute(
            select(func.count(FollowUpQuestionRecord.id)).where(
                FollowUpQuestionRecord.session_id == session_record.id,
                FollowUpQuestionRecord.generation_status.in_(["issued", "answered", "generated"]),
            )
        ).scalar_one()
    )
    per_question_count = int(
        db.execute(
            select(func.count(FollowUpQuestionRecord.id)).where(
                FollowUpQuestionRecord.session_id == session_record.id,
                FollowUpQuestionRecord.parent_question_id == original_question.id,
                FollowUpQuestionRecord.generation_status.in_(["issued", "answered", "generated"]),
            )
        ).scalar_one()
    )
    rem_minutes = _remaining_minutes(session_record)

    skip_reason: Optional[str] = None
    if not answer_text or not answer_text.strip():
        skip_reason = "Empty answer submitted; skipping follow-up."
    elif session_followup_count >= settings.max_followups_per_session:
        skip_reason = f"Reached maximum session follow-up limit ({settings.max_followups_per_session})."
    elif per_question_count >= settings.max_followups_per_question:
        skip_reason = f"Reached maximum per-question follow-up limit ({settings.max_followups_per_question})."
    elif next_depth > settings.max_followup_depth:
        skip_reason = f"Reached maximum follow-up depth ({settings.max_followup_depth})."
    elif rem_minutes < settings.min_remaining_minutes_for_followup:
        skip_reason = "Insufficient remaining interview time for a follow-up question."

    if skip_reason:
        return FollowUpDecisionResult(
            should_generate_followup=False,
            session_id=session_record.id,
            related_original_question_id=original_question.id,
            related_answer_id=related_answer_id,
            difficulty=target_diff,
            followup_depth=next_depth - 1,
            context_evidence=skip_reason,
            reason_for_asking=skip_reason if include_internal else None,
            generation_status="skipped",
        )

    # 2. Gather bounded context
    eval_signals: Optional[dict[str, Any]] = None
    if related_answer_id:
        ev = db.execute(
            select(AnswerEvaluationRecord).where(
                AnswerEvaluationRecord.answer_id == related_answer_id,
                AnswerEvaluationRecord.evaluation_status == "completed",
            )
        ).scalar_one_or_none()
        if ev and ev.feedback:
            eval_signals = {
                "overall_score": ev.overall_score,
                "incorrect_statements": ev.feedback.get("incorrect_statements", []),
                "missing_concepts": ev.feedback.get("missing_concepts", []),
                "limitations": ev.feedback.get("limitations", []),
            }

    resume_context: Optional[dict[str, Any]] = None
    res_rec = db.get(ResumeRecord, session_record.resume_id)
    if res_rec and res_rec.structured_profile:
        prof = CandidateProfile.model_validate(res_rec.structured_profile)
        resume_context = {
            "stated_skills": prof.skills.programming_languages[:5]
            + prof.skills.frameworks[:4]
            + prof.skills.ai_ml_genai_skills[:4],
            "projects": [
                {
                    "project_name": p.project_name,
                    "technologies_used": p.technologies_used,
                    "stated_contribution": p.stated_contribution,
                }
                for p in prof.projects[:4]
            ],
        }

    jd_context: Optional[dict[str, Any]] = None
    if session_record.jd_analysis_id:
        jd_rec = db.get(JobDescriptionAnalysisRecord, session_record.jd_analysis_id)
        if jd_rec and jd_rec.extracted_jd_profile:
            jd_prof = JDExtractionProfile.model_validate(jd_rec.extracted_jd_profile)
            jd_context = {
                "company_name": jd_rec.company_name,
                "job_title": jd_rec.job_title,
                "required_skills": jd_prof.required_skills.model_dump(),
            }

    ordered_orig = get_ordered_questions(db, session_record.question_set_id)
    prior_followups = list(
        db.execute(
            select(FollowUpQuestionRecord.question_text).where(
                FollowUpQuestionRecord.session_id == session_record.id
            )
        )
        .scalars()
        .all()
    )
    previously_asked = [q.question_text for q in ordered_orig] + prior_followups

    recent_messages = build_bounded_llm_context(
        db,
        session_id=session_record.id,
        window_turns=min(6, settings.interview_context_window_turns),
    )

    guidance = original_question.interviewer_guidance or {}
    orig_payload = {
        "id": original_question.id,
        "category": original_question.category,
        "subcategory": original_question.subcategory,
        "difficulty": original_question.difficulty,
        "question_text": original_question.question_text,
        "hidden_evaluation_criteria": guidance.get("evaluation_criteria", []),
    }
    budget_info = {
        "remaining_minutes": round(rem_minutes, 1),
        "session_followups_used": session_followup_count,
        "max_followups_per_session": settings.max_followups_per_session,
        "question_followups_used": per_question_count,
        "max_followups_per_question": settings.max_followups_per_question,
        "next_followup_depth": next_depth,
        "max_followup_depth": settings.max_followup_depth,
    }

    user_prompt = build_followup_user_prompt(
        category=original_question.category,
        target_difficulty=target_diff,
        original_question=orig_payload,
        candidate_answer=answer_text,
        evaluation_signals=eval_signals,
        candidate_resume_context=resume_context,
        jd_context=jd_context,
        recent_messages=recent_messages,
        previously_asked_questions=previously_asked,
        budget_info=budget_info,
    )

    llm_out, token_usage, latency_ms = _call_openai_for_followup(
        system_prompt=FOLLOWUP_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        settings=settings,
        openai_client=openai_client,
    )

    if not llm_out.should_generate_followup or not llm_out.followup_question_text:
        return FollowUpDecisionResult(
            should_generate_followup=False,
            session_id=session_record.id,
            related_original_question_id=original_question.id,
            related_answer_id=related_answer_id,
            difficulty=target_diff,
            followup_depth=next_depth - 1,
            context_evidence=llm_out.context_evidence,
            reason_for_asking=llm_out.reason_for_asking if include_internal else None,
            generation_status="skipped",
            model_name=settings.openai_model,
            total_tokens=token_usage.get("total_tokens"),
            latency_ms=latency_ms,
        )

    q_text = llm_out.followup_question_text.strip()
    if len(q_text) < 15 or _is_duplicate_question(
        q_text, previously_asked, settings, openai_client=openai_client
    ):
        logger.info("Suppressed invalid or duplicate follow-up question for session=%s", session_record.id)
        return FollowUpDecisionResult(
            should_generate_followup=False,
            session_id=session_record.id,
            related_original_question_id=original_question.id,
            related_answer_id=related_answer_id,
            difficulty=target_diff,
            followup_depth=next_depth - 1,
            context_evidence="Suppressed duplicate or overly short follow-up.",
            reason_for_asking="Duplicate/quality guard prevented issuing." if include_internal else None,
            generation_status="skipped",
            model_name=settings.openai_model,
            total_tokens=token_usage.get("total_tokens"),
            latency_ms=latency_ms,
        )

    followup_id = str(uuid.uuid4())
    status_val = "issued" if persist_if_generated else "generated"
    rec = FollowUpQuestionRecord(
        id=followup_id,
        session_id=session_record.id,
        parent_question_id=original_question.id,
        parent_followup_id=parent_followup.id if parent_followup else None,
        related_answer_id=related_answer_id,
        followup_type=llm_out.followup_type or "Deep-dive",
        question_text=q_text,
        target_concept=(llm_out.target_concept or original_question.subcategory)[:160],
        difficulty=target_diff,
        followup_depth=next_depth,
        priority=llm_out.priority,
        estimated_time_minutes=llm_out.estimated_response_time_minutes,
        generation_reason=llm_out.reason_for_asking,
        expected_response_focus=llm_out.expected_response_focus or "Clear technical explanation.",
        context_evidence=llm_out.context_evidence,
        generation_status=status_val,
        model_name=settings.openai_model,
        prompt_tokens=token_usage.get("prompt_tokens"),
        completion_tokens=token_usage.get("completion_tokens"),
        total_tokens=token_usage.get("total_tokens"),
        latency_ms=latency_ms,
    )

    if persist_if_generated:
        try:
            db.add(rec)
            db.commit()
            db.refresh(rec)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error saving follow-up question: %s", exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to persist follow-up question.") from exc

    return FollowUpDecisionResult(
        should_generate_followup=True,
        followup_id=followup_id if persist_if_generated else None,
        session_id=session_record.id,
        related_original_question_id=original_question.id,
        related_answer_id=related_answer_id,
        followup_type=rec.followup_type,  # type: ignore[arg-type]
        followup_question_text=rec.question_text,
        target_concept=rec.target_concept,
        difficulty=target_diff,
        followup_depth=next_depth,
        priority=rec.priority,  # type: ignore[arg-type]
        estimated_response_time_minutes=rec.estimated_time_minutes,
        context_evidence=rec.context_evidence,
        reason_for_asking=rec.generation_reason if include_internal else None,
        expected_response_focus=rec.expected_response_focus if include_internal else None,
        generation_status=status_val,
        model_name=rec.model_name,
        total_tokens=rec.total_tokens,
        latency_ms=rec.latency_ms,
        created_at=rec.created_at if persist_if_generated else None,
    )


def list_session_followups(
    db: Session,
    session_id: str,
    include_internal: bool = False,
) -> list[FollowUpDecisionResult]:
    """Return all follow-ups generated for a specific interview session."""
    sess = db.get(InterviewSessionRecord, session_id)
    if sess is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    stmt = (
        select(FollowUpQuestionRecord)
        .where(FollowUpQuestionRecord.session_id == session_id)
        .order_by(FollowUpQuestionRecord.created_at)
    )
    rows = db.execute(stmt).scalars().all()
    return [
        FollowUpDecisionResult(
            should_generate_followup=True,
            followup_id=r.id,
            session_id=r.session_id,
            related_original_question_id=r.parent_question_id,
            related_answer_id=r.related_answer_id,
            followup_type=r.followup_type,  # type: ignore[arg-type]
            followup_question_text=r.question_text,
            target_concept=r.target_concept,
            difficulty=r.difficulty,  # type: ignore[arg-type]
            followup_depth=r.followup_depth,
            priority=r.priority,  # type: ignore[arg-type]
            estimated_response_time_minutes=r.estimated_time_minutes,
            context_evidence=r.context_evidence,
            reason_for_asking=r.generation_reason if include_internal else None,
            expected_response_focus=r.expected_response_focus if include_internal else None,
            generation_status=r.generation_status,
            model_name=r.model_name,
            total_tokens=r.total_tokens,
            latency_ms=r.latency_ms,
            created_at=r.created_at,
        )
        for r in rows
    ]


def list_question_followups(
    db: Session,
    session_id: str,
    question_id: str,
    include_internal: bool = False,
) -> list[FollowUpDecisionResult]:
    """Return follow-ups linked to a specific original question within a session."""
    all_items = list_session_followups(db, session_id, include_internal=include_internal)
    return [item for item in all_items if item.related_original_question_id == question_id]
