"""Central Shared Interview Controller: transport-independent session & turn orchestration."""

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from openai import OpenAI
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import (
    DatabaseConnectionError,
    InterviewStateError,
    InterviewValidationError,
    MockSarthiError,
)
from backend.app.core.logging import get_logger
from backend.app.models.followup import FollowUpAnswerRecord, FollowUpQuestionRecord
from backend.app.models.interview import (
    InterviewAnswerRecord,
    InterviewSessionEventRecord,
    InterviewSessionRecord,
)
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.adaptive import AdaptiveDecisionResponse
from backend.app.schemas.evaluation import AnswerEvaluationResponse
from backend.app.schemas.followup import FollowUpCandidateView
from backend.app.schemas.interview import (
    CreateInterviewSessionRequest,
    EndInterviewRequest,
    InterviewAnswerResponse,
    InterviewProgressResponse,
    InterviewSessionResponse,
    InterviewTimerResponse,
    InterviewTurnResponse,
    InterviewerUtterance,
    SubmitAnswerRequest,
)
from backend.app.schemas.question import CandidateQuestionView
from backend.app.schemas.resume import CandidateProfile
from backend.app.services.adaptive_difficulty_service import (
    evaluate_and_select_next_question,
)
from backend.app.services.evaluation.service import (
    evaluate_submitted_answer,
    get_evaluation_by_answer,
)
from backend.app.services.followup_generation_service import (
    decide_and_generate_followup,
    get_active_issued_followup,
    to_followup_candidate_view,
)
from backend.app.services.interview.conversation_manager import (
    append_message,
    build_bounded_llm_context,
    get_conversation_history,
    update_rolling_context_summary,
)
from backend.app.services.interview.interviewer_service import generate_interviewer_turn
from backend.app.services.interview.question_sequencer import (
    get_active_question,
    get_answered_question_ids,
    get_next_question,
    get_ordered_questions,
    to_candidate_question_view,
)
from backend.app.services.interview.report_service import (
    compute_session_timer,
    get_session_config_flags,
    get_session_overall_score,
)

logger = get_logger("services.interview.controller")


def _record_event(
    db: Session,
    session_id: str,
    event_type: str,
    question_id: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
) -> None:
    db.add(
        InterviewSessionEventRecord(
            id=str(uuid.uuid4()),
            session_id=session_id,
            event_type=event_type,
            question_id=question_id,
            details=details,
        )
    )


def _get_session_or_404(db: Session, session_id: str) -> InterviewSessionRecord:
    try:
        record = db.get(InterviewSessionRecord, session_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching interview session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query interview session from PostgreSQL.") from exc

    if record is None:
        raise MockSarthiError("Interview session not found.", status_code=404)
    return record


def _assert_session_ownership(
    record: InterviewSessionRecord,
    candidate_session_id: Optional[str],
) -> None:
    if (
        candidate_session_id
        and record.candidate_session_id
        and record.candidate_session_id != candidate_session_id
    ):
        raise MockSarthiError("Access denied for this interview session.", status_code=403)


def _to_session_response(db: Session, record: InterviewSessionRecord) -> InterviewSessionResponse:
    feedback_mode, enable_followups = get_session_config_flags(db, record.id)
    overall_score = get_session_overall_score(db, record.id)
    return InterviewSessionResponse(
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
        overall_score=overall_score,
        total_tokens=record.total_tokens,
        started_at=record.started_at,
        ended_at=record.ended_at,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _compute_progress(db: Session, record: InterviewSessionRecord) -> InterviewProgressResponse:
    answered_count = len(get_answered_question_ids(db, record.id))
    total = max(1, record.total_questions)
    remaining = max(0, record.total_questions - answered_count)
    pct = round((answered_count / total) * 100.0, 2)
    followups_asked = (
        db.execute(
            select(func.count(FollowUpQuestionRecord.id)).where(
                FollowUpQuestionRecord.session_id == record.id,
                FollowUpQuestionRecord.generation_status.in_(["issued", "answered"]),
            )
        ).scalar()
        or 0
    )
    timer = compute_session_timer(db, record)
    return InterviewProgressResponse(
        session_id=record.id,
        status=record.status,  # type: ignore[arg-type]
        current_question_position=record.current_question_position,
        total_questions=record.total_questions,
        answered_questions=answered_count,
        remaining_questions=remaining,
        total_followups_asked=int(followups_asked),
        completion_percentage=pct,
        duration_minutes=record.duration_minutes,
        elapsed_seconds=timer.elapsed_seconds,
        remaining_seconds=timer.remaining_seconds,
        is_time_expired=timer.is_expired,
    )


def _build_session_context(db: Session, record: InterviewSessionRecord) -> dict[str, Any]:
    """Build safe, non-sensitive candidate/session context for the AI interviewer."""
    resume_record = db.get(ResumeRecord, record.resume_id)
    candidate_name = None
    top_skills: list[str] = []
    project_names: list[str] = []

    if resume_record and resume_record.structured_profile:
        profile = CandidateProfile.model_validate(resume_record.structured_profile)
        candidate_name = profile.personal_information.full_name
        top_skills = (
            profile.skills.programming_languages[:4]
            + profile.skills.frameworks[:3]
            + profile.skills.ai_ml_genai_skills[:3]
        )
        project_names = [p.project_name for p in profile.projects[:3]]

    return {
        "target_role": record.target_role,
        "category": record.category,
        "communication_mode": record.communication_mode,
        "total_questions": record.total_questions,
        "duration_minutes": record.duration_minutes,
        "candidate_summary": {
            "name": candidate_name,
            "stated_skills": top_skills,
            "stated_projects": project_names,
        },
    }


def create_interview_session(
    db: Session,
    request: CreateInterviewSessionRequest,
) -> InterviewSessionResponse:
    """Create a new interview session in CREATED state from a Phase 4 question set."""
    try:
        qset = db.get(QuestionSetRecord, request.question_set_id)
    except SQLAlchemyError as exc:
        logger.error("Database error loading question_set_id=%s: %s", request.question_set_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query question set from PostgreSQL.") from exc

    if qset is None:
        raise MockSarthiError("Selected question set was not found.", status_code=404)
    if qset.generation_status != "completed":
        raise InterviewValidationError("Selected question set is not completed.")

    ordered_questions = get_ordered_questions(db, qset.id)
    if not ordered_questions:
        raise InterviewValidationError("Selected question set contains zero questions.")

    session_id = str(uuid.uuid4())
    record = InterviewSessionRecord(
        id=session_id,
        candidate_session_id=request.candidate_session_id or qset.session_id,
        question_set_id=qset.id,
        resume_id=qset.resume_id,
        jd_analysis_id=qset.jd_analysis_id,
        target_role=qset.target_role,
        category=qset.category,
        difficulty=qset.difficulty,
        communication_mode=request.communication_mode,
        status="CREATED",
        current_question_position=0,
        total_questions=len(ordered_questions),
        duration_minutes=qset.duration_minutes,
    )

    try:
        db.add(record)
        _record_event(
            db,
            session_id=session_id,
            event_type="INTERVIEW_CREATED",
            details={
                "question_set_id": qset.id,
                "communication_mode": request.communication_mode,
                "total_questions": len(ordered_questions),
                "enable_followups": request.enable_followups,
                "feedback_mode": request.feedback_mode,
            },
        )
        db.commit()
        db.refresh(record)
        logger.info("Created interview session id=%s (%s)", session_id, request.communication_mode)
        return _to_session_response(db, record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating interview session: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to create interview session in PostgreSQL.") from exc


def list_interview_sessions(
    db: Session,
    candidate_session_id: Optional[str] = None,
    limit: int = 25,
) -> list[InterviewSessionResponse]:
    """List interview sessions ordered from newest to oldest."""
    stmt = (
        select(InterviewSessionRecord)
        .order_by(desc(InterviewSessionRecord.created_at))
        .limit(limit)
    )
    if candidate_session_id:
        stmt = stmt.where(InterviewSessionRecord.candidate_session_id == candidate_session_id)

    try:
        records = db.execute(stmt).scalars().all()
        return [_to_session_response(db, r) for r in records]
    except SQLAlchemyError as exc:
        logger.error("Database error listing interview sessions: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query interview sessions from PostgreSQL.") from exc


def get_interview_session(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> InterviewSessionResponse:
    """Retrieve an interview session by ID."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    return _to_session_response(db, record)


def get_interview_progress(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> InterviewProgressResponse:
    """Return deterministic progress metrics for a session."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    return _compute_progress(db, record)


def get_session_timer(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
) -> InterviewTimerResponse:
    """Return server-authoritative elapsed and remaining time for an interview session."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    return compute_session_timer(db, record)


def _are_followups_enabled(
    db: Session,
    session_id: str,
    settings: Settings,
) -> bool:
    if not settings.followup_auto_enabled:
        return False
    stmt = (
        select(InterviewSessionEventRecord)
        .where(
            InterviewSessionEventRecord.session_id == session_id,
            InterviewSessionEventRecord.event_type == "INTERVIEW_CREATED",
        )
        .limit(1)
    )
    ev = db.execute(stmt).scalar_one_or_none()
    if ev and ev.details and "enable_followups" in ev.details:
        return bool(ev.details["enable_followups"])
    return True


def _followup_to_candidate_view(
    db: Session,
    followup: FollowUpQuestionRecord,
) -> CandidateQuestionView:
    parent = db.get(GeneratedQuestionRecord, followup.parent_question_id)
    return CandidateQuestionView(
        id=followup.id,
        order_index=parent.order_index if parent else 1,
        question_text=followup.question_text,
        category=parent.category if parent else "Technical",
        subcategory=followup.target_concept,
        difficulty=followup.difficulty,
        question_type=f"Follow-Up ({followup.followup_type})",
        related_skill=followup.target_concept,
        related_concept=followup.target_concept,
        source_context="resume",
        source_evidence=followup.context_evidence,
        estimated_time_minutes=followup.estimated_time_minutes,
        coding_spec=None,
    )


def get_current_question(db: Session, session_id: str) -> CandidateQuestionView:
    """Return the currently active question for an IN_PROGRESS or PAUSED session."""
    record = _get_session_or_404(db, session_id)
    if record.status == "CREATED":
        raise InterviewStateError("Interview has not started yet. Start the interview first.")
    if record.status in {"COMPLETED", "CANCELLED"}:
        raise InterviewStateError(f"Interview is already {record.status}; no active question.")

    active_followup = get_active_issued_followup(db, record.id)
    if active_followup is not None:
        return _followup_to_candidate_view(db, active_followup)

    active = get_active_question(db, record)
    if active is None:
        raise InterviewStateError("No active question found for the current session position.")
    return to_candidate_question_view(active)


def start_interview(
    db: Session,
    session_id: str,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> InterviewTurnResponse:
    """Transition CREATED -> IN_PROGRESS, deliver intro + first question, and persist."""
    record = _get_session_or_404(db, session_id)
    if record.status != "CREATED":
        raise InterviewStateError(
            f"Cannot start interview in '{record.status}' state. Only CREATED sessions can be started."
        )

    ordered = get_ordered_questions(db, record.question_set_id)
    if not ordered:
        raise InterviewValidationError("Question set has no questions.")
    first_question = ordered[0]

    session_context = _build_session_context(db, record)
    # Call LLM BEFORE mutating DB state so an API failure leaves session cleanly in CREATED.
    llm_turn, tokens_used, latency_ms = generate_interviewer_turn(
        turn_type="introduction",
        session_context=session_context,
        recent_messages=[],
        settings=settings,
        scheduled_question=first_question.question_text,
        context_summary=record.context_summary,
        openai_client=openai_client,
    )

    try:
        record.status = "IN_PROGRESS"
        record.current_question_position = first_question.order_index
        record.started_at = datetime.now(timezone.utc)
        if tokens_used:
            record.total_tokens += tokens_used

        msg = append_message(
            db,
            session_id=record.id,
            role="interviewer",
            content=llm_turn.interviewer_message,
            question_id=first_question.id,
        )
        _record_event(db, session_id=record.id, event_type="INTERVIEW_STARTED")
        _record_event(
            db,
            session_id=record.id,
            event_type="QUESTION_ISSUED",
            question_id=first_question.id,
            details={"order_index": first_question.order_index},
        )
        db.commit()
        db.refresh(record)
        db.refresh(msg)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error starting interview session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to start interview session in PostgreSQL.") from exc

    return InterviewTurnResponse(
        session=_to_session_response(db, record),
        interviewer_utterance=InterviewerUtterance(
            text=llm_turn.interviewer_message,
            utterance_type="introduction",
            question_id=first_question.id,
            turn_number=msg.turn_number,
            communication_mode=record.communication_mode,  # type: ignore[arg-type]
        ),
        active_question=to_candidate_question_view(first_question),
        progress=_compute_progress(db, record),
        timer=compute_session_timer(db, record),
        llm_tokens_used=tokens_used,
        llm_latency_ms=latency_ms,
    )


def submit_candidate_answer(
    db: Session,
    session_id: str,
    request: SubmitAnswerRequest,
    settings: Settings,
    openai_client: Optional[OpenAI] = None,
) -> InterviewTurnResponse:
    """Validate answer against active question, generate transition/closing, and persist."""
    record = _get_session_or_404(db, session_id)
    if record.status != "IN_PROGRESS":
        raise InterviewStateError(
            f"Cannot submit answer when interview status is '{record.status}'. Session must be IN_PROGRESS."
        )

    pre_timer = compute_session_timer(db, record)
    if pre_timer.is_expired:
        try:
            record.status = "COMPLETED"
            record.ended_at = datetime.now(timezone.utc)
            _record_event(
                db,
                session_id=record.id,
                event_type="INTERVIEW_TIME_EXPIRED",
                details={"elapsed_seconds": pre_timer.elapsed_seconds},
            )
            _record_event(
                db,
                session_id=record.id,
                event_type="INTERVIEW_COMPLETED",
                details={"reason": "duration_expired"},
            )
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error completing expired session=%s: %s", session_id, exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to finalize expired interview session.") from exc
        raise InterviewStateError("Interview duration has expired. Session has been completed.")

    answer_text = request.answer_text.strip()
    if not answer_text:
        raise InterviewValidationError("Answer text cannot be empty.")
    if len(answer_text) > settings.max_answer_chars:
        raise InterviewValidationError(
            f"Answer exceeds maximum length of {settings.max_answer_chars} characters."
        )

    active_followup = get_active_issued_followup(db, record.id)
    recent_messages = build_bounded_llm_context(
        db,
        session_id=record.id,
        window_turns=settings.interview_context_window_turns,
    )
    rolling_summary = update_rolling_context_summary(
        db,
        session_id=record.id,
        window_turns=settings.interview_context_window_turns,
    )
    if rolling_summary is not None:
        record.context_summary = rolling_summary
    session_context = _build_session_context(db, record)
    followups_enabled = _are_followups_enabled(db, record.id, settings)
    feedback_mode, _ = get_session_config_flags(db, record.id)

    # Branch A: Candidate is answering an active follow-up question.
    if active_followup is not None:
        if request.question_id != active_followup.id:
            raise InterviewValidationError(
                "Submitted question_id does not match the currently active follow-up question."
            )

        parent_question = db.get(GeneratedQuestionRecord, active_followup.parent_question_id)
        try:
            f_answer = FollowUpAnswerRecord(
                id=str(uuid.uuid4()),
                session_id=record.id,
                followup_id=active_followup.id,
                parent_question_id=active_followup.parent_question_id,
                answer_content=answer_text,
                submission_status="submitted",
            )
            db.add(f_answer)
            active_followup.generation_status = "answered"
            append_message(
                db,
                session_id=record.id,
                role="candidate",
                content=answer_text,
                question_id=active_followup.parent_question_id,
            )
            _record_event(
                db,
                session_id=record.id,
                event_type="FOLLOWUP_ANSWER_SUBMITTED",
                question_id=active_followup.parent_question_id,
                details={"followup_id": active_followup.id, "input_source": request.input_source},
            )
            db.commit()
            db.refresh(f_answer)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error saving follow-up answer: %s", exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to save follow-up answer to PostgreSQL.") from exc

        followup_view: Optional[FollowUpCandidateView] = None
        next_followup_rec: Optional[FollowUpQuestionRecord] = None
        if followups_enabled and parent_question is not None:
            try:
                f_res = decide_and_generate_followup(
                    db=db,
                    session_record=record,
                    original_question=parent_question,
                    answer_text=answer_text,
                    settings=settings,
                    related_answer_id=active_followup.related_answer_id,
                    parent_followup=active_followup,
                    persist_if_generated=True,
                    openai_client=openai_client,
                )
                if f_res.should_generate_followup and f_res.followup_id:
                    next_followup_rec = db.get(FollowUpQuestionRecord, f_res.followup_id)
                    if next_followup_rec is not None:
                        followup_view = to_followup_candidate_view(next_followup_rec)
            except MockSarthiError as exc:
                logger.warning("Follow-up chain check failed safely (%s); advancing.", exc.message)

        next_orig_question: Optional[GeneratedQuestionRecord] = None
        adaptive_decision: Optional[AdaptiveDecisionResponse] = None
        if next_followup_rec is None:
            if record.difficulty == "Adaptive" and parent_question is not None:
                next_orig_question, adaptive_decision = evaluate_and_select_next_question(
                    db=db,
                    session_record=record,
                    last_question=parent_question,
                    settings=settings,
                    openai_client=openai_client,
                )
            else:
                next_orig_question = get_next_question(db, record)

        scheduled_text = (
            next_followup_rec.question_text
            if next_followup_rec is not None
            else (next_orig_question.question_text if next_orig_question is not None else None)
        )
        turn_type = "question_transition" if scheduled_text is not None else "closing"

        llm_turn, tokens_used, latency_ms = generate_interviewer_turn(
            turn_type=turn_type,
            session_context=session_context,
            recent_messages=recent_messages,
            settings=settings,
            scheduled_question=scheduled_text,
            candidate_latest_answer=answer_text,
            context_summary=record.context_summary,
            openai_client=openai_client,
        )

        try:
            interviewer_msg = append_message(
                db,
                session_id=record.id,
                role="interviewer",
                content=llm_turn.interviewer_message,
                question_id=(
                    next_followup_rec.parent_question_id
                    if next_followup_rec is not None
                    else (next_orig_question.id if next_orig_question else None)
                ),
            )
            if tokens_used:
                record.total_tokens += tokens_used

            if next_followup_rec is not None:
                _record_event(
                    db,
                    session_id=record.id,
                    event_type="FOLLOWUP_ISSUED",
                    question_id=next_followup_rec.parent_question_id,
                    details={"followup_id": next_followup_rec.id, "depth": next_followup_rec.followup_depth},
                )
            elif next_orig_question is not None:
                record.current_question_position = next_orig_question.order_index
                _record_event(
                    db,
                    session_id=record.id,
                    event_type="QUESTION_ISSUED",
                    question_id=next_orig_question.id,
                    details={"order_index": next_orig_question.order_index},
                )
            else:
                record.status = "COMPLETED"
                record.ended_at = datetime.now(timezone.utc)
                _record_event(db, session_id=record.id, event_type="INTERVIEW_COMPLETED")

            db.commit()
            db.refresh(record)
            db.refresh(interviewer_msg)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error advancing after follow-up: %s", exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to advance interview after follow-up.") from exc

        active_q_view = (
            _followup_to_candidate_view(db, next_followup_rec)
            if next_followup_rec is not None
            else (to_candidate_question_view(next_orig_question) if next_orig_question else None)
        )
        return InterviewTurnResponse(
            session=_to_session_response(db, record),
            interviewer_utterance=InterviewerUtterance(
                text=llm_turn.interviewer_message,
                utterance_type="question_transition" if scheduled_text else "closing",
                question_id=(
                    next_followup_rec.id
                    if next_followup_rec is not None
                    else (next_orig_question.id if next_orig_question else None)
                ),
                turn_number=interviewer_msg.turn_number,
                communication_mode=record.communication_mode,  # type: ignore[arg-type]
            ),
            active_question=active_q_view,
            progress=_compute_progress(db, record),
            timer=compute_session_timer(db, record),
            submitted_answer=InterviewAnswerResponse(
                id=f_answer.id,
                session_id=f_answer.session_id,
                question_id=f_answer.followup_id,
                answer_content=f_answer.answer_content,
                submission_status=f_answer.submission_status,
                submitted_at=f_answer.submitted_at,
            ),
            adaptive_decision=adaptive_decision,
            followup_question=followup_view,
            llm_tokens_used=tokens_used,
            llm_latency_ms=latency_ms,
        )

    # Branch B: Candidate is answering an original Phase 4 question.
    active_question = get_active_question(db, record)
    if active_question is None:
        raise InterviewStateError("No active question is currently issued.")

    if request.question_id != active_question.id:
        raise InterviewValidationError(
            "Submitted question_id does not match the currently active issued question."
        )

    answered_ids = get_answered_question_ids(db, record.id)
    if active_question.id in answered_ids:
        raise InterviewStateError("An answer has already been submitted for this question.")

    adaptive_decision: Optional[AdaptiveDecisionResponse] = None
    evaluation_response: Optional[AnswerEvaluationResponse] = None
    followup_view: Optional[FollowUpCandidateView] = None

    if record.difficulty == "Adaptive" or followups_enabled:
        # Persist candidate answer first so Phase 6 evaluation, Phase 7 adaptive, and Phase 8 follow-up can inspect it.
        try:
            answer_record = InterviewAnswerRecord(
                id=str(uuid.uuid4()),
                session_id=record.id,
                question_id=active_question.id,
                answer_content=answer_text,
                submission_status="submitted",
            )
            db.add(answer_record)
            append_message(
                db,
                session_id=record.id,
                role="candidate",
                content=answer_text,
                question_id=active_question.id,
            )
            _record_event(
                db,
                session_id=record.id,
                event_type="ANSWER_SUBMITTED",
                question_id=active_question.id,
                details={"input_source": request.input_source},
            )
            db.commit()
            db.refresh(answer_record)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error saving answer for session=%s: %s", session_id, exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to save candidate answer to PostgreSQL.") from exc

        # Phase 6: Evaluation
        if settings.evaluation_auto_on_submit:
            try:
                evaluation_response = evaluate_submitted_answer(
                    db=db,
                    answer_id=answer_record.id,
                    settings=settings,
                    session_id=record.id,
                    openai_client=openai_client,
                )
            except MockSarthiError as exc:
                logger.warning(
                    "Answer evaluation failed for answer_id=%s (session preserved): %s",
                    answer_record.id,
                    exc.message,
                )
                try:
                    evaluation_response = get_evaluation_by_answer(
                        db=db,
                        answer_id=answer_record.id,
                        session_id=record.id,
                    )
                except MockSarthiError:
                    evaluation_response = None

        # Phase 7: Adaptive Difficulty (only when Adaptive)
        adapted_question: Optional[GeneratedQuestionRecord] = None
        if record.difficulty == "Adaptive":
            adapted_question, adaptive_decision = evaluate_and_select_next_question(
                db=db,
                session_record=record,
                last_question=active_question,
                settings=settings,
                openai_client=openai_client,
            )

        # Phase 8: Contextual Follow-Up Decision
        issued_followup: Optional[FollowUpQuestionRecord] = None
        if followups_enabled:
            try:
                f_res = decide_and_generate_followup(
                    db=db,
                    session_record=record,
                    original_question=active_question,
                    answer_text=answer_text,
                    settings=settings,
                    related_answer_id=answer_record.id,
                    persist_if_generated=True,
                    openai_client=openai_client,
                )
                if f_res.should_generate_followup and f_res.followup_id:
                    issued_followup = db.get(FollowUpQuestionRecord, f_res.followup_id)
                    if issued_followup is not None:
                        followup_view = to_followup_candidate_view(issued_followup)
            except MockSarthiError as exc:
                logger.warning(
                    "Follow-up generation failed for session=%s (%s); continuing safely to next question.",
                    record.id,
                    exc.message,
                )

        next_question: Optional[GeneratedQuestionRecord] = None
        if issued_followup is None:
            next_question = (
                adapted_question if record.difficulty == "Adaptive" else get_next_question(db, record)
            )

        scheduled_text = (
            issued_followup.question_text
            if issued_followup is not None
            else (next_question.question_text if next_question is not None else None)
        )
        turn_type = "question_transition" if scheduled_text is not None else "closing"

        llm_turn, tokens_used, latency_ms = generate_interviewer_turn(
            turn_type=turn_type,
            session_context=session_context,
            recent_messages=recent_messages,
            settings=settings,
            scheduled_question=scheduled_text,
            candidate_latest_answer=answer_text,
            context_summary=record.context_summary,
            openai_client=openai_client,
        )

        try:
            interviewer_msg = append_message(
                db,
                session_id=record.id,
                role="interviewer",
                content=llm_turn.interviewer_message,
                question_id=(
                    issued_followup.parent_question_id
                    if issued_followup is not None
                    else (next_question.id if next_question else None)
                ),
            )
            if tokens_used:
                record.total_tokens += tokens_used

            if issued_followup is not None:
                _record_event(
                    db,
                    session_id=record.id,
                    event_type="FOLLOWUP_ISSUED",
                    question_id=active_question.id,
                    details={"followup_id": issued_followup.id, "depth": issued_followup.followup_depth},
                )
            elif next_question is not None:
                record.current_question_position = next_question.order_index
                _record_event(
                    db,
                    session_id=record.id,
                    event_type="ADAPTIVE_QUESTION_ISSUED" if record.difficulty == "Adaptive" else "QUESTION_ISSUED",
                    question_id=next_question.id,
                    details={"order_index": next_question.order_index, "difficulty": next_question.difficulty},
                )
            else:
                record.status = "COMPLETED"
                record.ended_at = datetime.now(timezone.utc)
                _record_event(db, session_id=record.id, event_type="INTERVIEW_COMPLETED")

            db.commit()
            db.refresh(record)
            db.refresh(interviewer_msg)
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error advancing session=%s: %s", session_id, exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to advance interview session in PostgreSQL.") from exc

        active_q_view = (
            _followup_to_candidate_view(db, issued_followup)
            if issued_followup is not None
            else (to_candidate_question_view(next_question) if next_question else None)
        )
        return InterviewTurnResponse(
            session=_to_session_response(db, record),
            interviewer_utterance=InterviewerUtterance(
                text=llm_turn.interviewer_message,
                utterance_type="question_transition" if scheduled_text else "closing",
                question_id=(
                    issued_followup.id
                    if issued_followup is not None
                    else (next_question.id if next_question else None)
                ),
                turn_number=interviewer_msg.turn_number,
                communication_mode=record.communication_mode,  # type: ignore[arg-type]
            ),
            active_question=active_q_view,
            progress=_compute_progress(db, record),
            timer=compute_session_timer(db, record),
            submitted_answer=InterviewAnswerResponse(
                id=answer_record.id,
                session_id=answer_record.session_id,
                question_id=answer_record.question_id,
                answer_content=answer_record.answer_content,
                submission_status=answer_record.submission_status,
                submitted_at=answer_record.submitted_at,
            ),
            evaluation=None if feedback_mode == "simulation" else evaluation_response,
            adaptive_decision=adaptive_decision,
            followup_question=followup_view,
            llm_tokens_used=tokens_used,
            llm_latency_ms=latency_ms,
        )

    # Fixed difficulty + followups disabled (preserves exact Phase 5 transactional safety)
    next_question = get_next_question(db, record)
    turn_type = "question_transition" if next_question is not None else "closing"
    llm_turn, tokens_used, latency_ms = generate_interviewer_turn(
        turn_type=turn_type,
        session_context=session_context,
        recent_messages=recent_messages,
        settings=settings,
        scheduled_question=next_question.question_text if next_question else None,
        candidate_latest_answer=answer_text,
        context_summary=record.context_summary,
        openai_client=openai_client,
    )

    try:
        answer_record = InterviewAnswerRecord(
            id=str(uuid.uuid4()),
            session_id=record.id,
            question_id=active_question.id,
            answer_content=answer_text,
            submission_status="submitted",
        )
        db.add(answer_record)

        append_message(
            db,
            session_id=record.id,
            role="candidate",
            content=answer_text,
            question_id=active_question.id,
        )
        _record_event(
            db,
            session_id=record.id,
            event_type="ANSWER_SUBMITTED",
            question_id=active_question.id,
            details={"input_source": request.input_source},
        )

        interviewer_msg = append_message(
            db,
            session_id=record.id,
            role="interviewer",
            content=llm_turn.interviewer_message,
            question_id=next_question.id if next_question else None,
        )

        if tokens_used:
            record.total_tokens += tokens_used

        if next_question is not None:
            record.current_question_position = next_question.order_index
            _record_event(
                db,
                session_id=record.id,
                event_type="QUESTION_ISSUED",
                question_id=next_question.id,
                details={"order_index": next_question.order_index},
            )
        else:
            record.status = "COMPLETED"
            record.ended_at = datetime.now(timezone.utc)
            _record_event(db, session_id=record.id, event_type="INTERVIEW_COMPLETED")

        db.commit()
        db.refresh(record)
        db.refresh(answer_record)
        db.refresh(interviewer_msg)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error submitting answer for session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to save candidate answer to PostgreSQL.") from exc

    if settings.evaluation_auto_on_submit:
        try:
            evaluation_response = evaluate_submitted_answer(
                db=db,
                answer_id=answer_record.id,
                settings=settings,
                session_id=record.id,
                openai_client=openai_client,
            )
        except MockSarthiError as exc:
            logger.warning(
                "Answer evaluation failed for answer_id=%s (session preserved): %s",
                answer_record.id,
                exc.message,
            )
            try:
                evaluation_response = get_evaluation_by_answer(
                    db=db,
                    answer_id=answer_record.id,
                    session_id=record.id,
                )
            except MockSarthiError:
                evaluation_response = None

    return InterviewTurnResponse(
        session=_to_session_response(db, record),
        interviewer_utterance=InterviewerUtterance(
            text=llm_turn.interviewer_message,
            utterance_type="question_transition" if next_question else "closing",
            question_id=next_question.id if next_question else None,
            turn_number=interviewer_msg.turn_number,
            communication_mode=record.communication_mode,  # type: ignore[arg-type]
        ),
        active_question=to_candidate_question_view(next_question) if next_question else None,
        progress=_compute_progress(db, record),
        timer=compute_session_timer(db, record),
        submitted_answer=InterviewAnswerResponse(
            id=answer_record.id,
            session_id=answer_record.session_id,
            question_id=answer_record.question_id,
            answer_content=answer_record.answer_content,
            submission_status=answer_record.submission_status,
            submitted_at=answer_record.submitted_at,
        ),
        evaluation=None if feedback_mode == "simulation" else evaluation_response,
        adaptive_decision=adaptive_decision,
        llm_tokens_used=tokens_used,
        llm_latency_ms=latency_ms,
    )


def pause_interview(db: Session, session_id: str) -> InterviewSessionResponse:
    """Pause an IN_PROGRESS interview session."""
    record = _get_session_or_404(db, session_id)
    if record.status != "IN_PROGRESS":
        raise InterviewStateError(
            f"Cannot pause interview in '{record.status}' state. Only IN_PROGRESS sessions can be paused."
        )

    try:
        record.status = "PAUSED"
        _record_event(db, session_id=record.id, event_type="INTERVIEW_PAUSED")
        db.commit()
        db.refresh(record)
        if record.status == "COMPLETED":
            from backend.app.services.personalization_service import on_interview_completed

            on_interview_completed(db, get_settings(), record)
        return _to_session_response(db, record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error pausing session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to pause interview session.") from exc


def resume_interview(db: Session, session_id: str) -> InterviewSessionResponse:
    """Resume a PAUSED interview session."""
    record = _get_session_or_404(db, session_id)
    if record.status != "PAUSED":
        raise InterviewStateError(
            f"Cannot resume interview in '{record.status}' state. Only PAUSED sessions can be resumed."
        )

    try:
        record.status = "IN_PROGRESS"
        _record_event(db, session_id=record.id, event_type="INTERVIEW_RESUMED")
        db.commit()
        db.refresh(record)
        if record.status == "COMPLETED":
            from backend.app.services.personalization_service import on_interview_completed

            on_interview_completed(db, get_settings(), record)
        return _to_session_response(db, record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error resuming session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to resume interview session.") from exc


def end_interview(
    db: Session,
    session_id: str,
    request: EndInterviewRequest,
) -> InterviewSessionResponse:
    """End (COMPLETED) or cancel (CANCELLED) an active or created interview session."""
    record = _get_session_or_404(db, session_id)
    if record.status in {"COMPLETED", "CANCELLED"}:
        raise InterviewStateError(f"Interview session is already '{record.status}'.")

    new_status = "CANCELLED" if request.cancel else "COMPLETED"
    event_type = "INTERVIEW_CANCELLED" if request.cancel else "INTERVIEW_COMPLETED"

    try:
        record.status = new_status
        record.ended_at = datetime.now(timezone.utc)
        _record_event(
            db,
            session_id=record.id,
            event_type=event_type,
            details={"reason": request.reason} if request.reason else None,
        )
        try:
            from backend.app.services.recording.recording_service import (
                auto_stop_active_recordings_for_session,
            )

            auto_stop_active_recordings_for_session(db, record.id)
        except Exception as rec_exc:
            logger.warning("Auto-stop recording hook failed safely for session=%s: %s", record.id, rec_exc)
        db.commit()
        db.refresh(record)
        if record.status == "COMPLETED":
            from backend.app.services.personalization_service import on_interview_completed

            on_interview_completed(db, get_settings(), record)
        return _to_session_response(db, record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error ending session=%s: %s", session_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to end interview session.") from exc


def get_session_history(
    db: Session,
    session_id: str,
    candidate_session_id: Optional[str] = None,
):
    """Return isolated, ordered conversation history for an interview session."""
    record = _get_session_or_404(db, session_id)
    _assert_session_ownership(record, candidate_session_id)
    return get_conversation_history(db, session_id)
