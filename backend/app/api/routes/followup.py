"""Intelligent Contextual Follow-up Engine API routes (Phase 8)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.exceptions import FollowUpValidationError, MockSarthiError
from backend.app.database.session import get_db
from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.schemas.followup import FollowUpDecisionResult, FollowUpTriggerRequest
from backend.app.services.followup_generation_service import (
    decide_and_generate_followup,
    list_question_followups,
    list_session_followups,
)
from backend.app.services.interview.question_sequencer import get_active_question

router = APIRouter(prefix="/api/v1/followups", tags=["Contextual Follow-ups"])


@router.post(
    "/sessions/{session_id}/decide",
    response_model=FollowUpDecisionResult,
    summary="Evaluate and optionally generate a contextual follow-up for a session",
)
def decide_followup(
    session_id: str,
    request: FollowUpTriggerRequest = FollowUpTriggerRequest(),
    include_internal: bool = Query(default=False),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> FollowUpDecisionResult:
    """Inspect the latest answer/question in a session and decide whether to generate a follow-up."""
    sess = db.get(InterviewSessionRecord, session_id)
    if sess is None:
        raise MockSarthiError("Interview session not found.", status_code=404)

    question: GeneratedQuestionRecord | None = None
    if request.question_id:
        question = db.get(GeneratedQuestionRecord, request.question_id)
        if question is None or question.question_set_id != sess.question_set_id:
            raise MockSarthiError("Question does not belong to this session.", status_code=403)
    else:
        question = get_active_question(db, sess)

    if question is None:
        raise FollowUpValidationError("No active or specified question found for follow-up.")

    answer_rec: InterviewAnswerRecord | None = None
    if request.answer_id:
        answer_rec = db.get(InterviewAnswerRecord, request.answer_id)
        if answer_rec is None or answer_rec.session_id != sess.id:
            raise MockSarthiError("Answer does not belong to this session.", status_code=403)
    else:
        answer_rec = (
            db.query(InterviewAnswerRecord)
            .filter(
                InterviewAnswerRecord.session_id == sess.id,
                InterviewAnswerRecord.question_id == question.id,
            )
            .order_by(InterviewAnswerRecord.submitted_at.desc())
            .first()
        )

    if answer_rec is None:
        raise FollowUpValidationError("No submitted answer found for this question.")

    return decide_and_generate_followup(
        db=db,
        session_record=sess,
        original_question=question,
        answer_text=answer_rec.answer_content,
        settings=settings,
        related_answer_id=answer_rec.id,
        persist_if_generated=request.issue_immediately,
        include_internal=include_internal,
    )


@router.get(
    "/sessions/{session_id}",
    response_model=list[FollowUpDecisionResult],
    summary="List follow-up history for an interview session",
)
def get_session_followups(
    session_id: str,
    include_internal: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[FollowUpDecisionResult]:
    """Return all contextual follow-ups generated during the interview session."""
    return list_session_followups(db=db, session_id=session_id, include_internal=include_internal)


@router.get(
    "/sessions/{session_id}/questions/{question_id}",
    response_model=list[FollowUpDecisionResult],
    summary="List follow-ups linked to an original question",
)
def get_question_followups(
    session_id: str,
    question_id: str,
    include_internal: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[FollowUpDecisionResult]:
    """Return follow-ups linked to a specific original question in the session."""
    return list_question_followups(
        db=db,
        session_id=session_id,
        question_id=question_id,
        include_internal=include_internal,
    )
