"""Shared AI Interview Engine API routes (Phase 5)."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.database.session import get_db
from backend.app.schemas.interview import (
    CreateInterviewSessionRequest,
    EndInterviewRequest,
    InterviewMessageResponse,
    InterviewProgressResponse,
    InterviewSessionResponse,
    InterviewTurnResponse,
    SubmitAnswerRequest,
)
from backend.app.schemas.question import CandidateQuestionView
from backend.app.services.interview.controller import (
    create_interview_session,
    end_interview,
    get_current_question,
    get_interview_progress,
    get_interview_session,
    get_session_history,
    list_interview_sessions,
    pause_interview,
    resume_interview,
    start_interview,
    submit_candidate_answer,
)

router = APIRouter(prefix="/api/v1/interviews", tags=["Interview Engine"])


@router.post(
    "/sessions",
    response_model=InterviewSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new interview session",
)
def create_session(
    request: CreateInterviewSessionRequest,
    db: Session = Depends(get_db),
) -> InterviewSessionResponse:
    """Create a session in CREATED state from a Phase 4 question set."""
    return create_interview_session(db=db, request=request)


@router.get(
    "/sessions",
    response_model=list[InterviewSessionResponse],
    summary="List interview sessions",
)
def list_sessions(
    candidate_session_id: Optional[str] = Query(default=None),
    limit: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[InterviewSessionResponse]:
    """List interview sessions ordered from newest to oldest."""
    return list_interview_sessions(db=db, candidate_session_id=candidate_session_id, limit=limit)


@router.get(
    "/sessions/{session_id}",
    response_model=InterviewSessionResponse,
    summary="Get interview session details",
)
def get_session(
    session_id: str,
    db: Session = Depends(get_db),
) -> InterviewSessionResponse:
    """Return full metadata and state of an interview session."""
    return get_interview_session(db=db, session_id=session_id)


@router.post(
    "/sessions/{session_id}/start",
    response_model=InterviewTurnResponse,
    summary="Start an interview session",
)
def start_session(
    session_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InterviewTurnResponse:
    """Transition CREATED -> IN_PROGRESS and return the interviewer greeting + Q1."""
    return start_interview(db=db, session_id=session_id, settings=settings)


@router.get(
    "/sessions/{session_id}/current-question",
    response_model=CandidateQuestionView,
    summary="Get the currently active interview question",
)
def current_question(
    session_id: str,
    db: Session = Depends(get_db),
) -> CandidateQuestionView:
    """Return the active issued question without internal evaluation guidance."""
    return get_current_question(db=db, session_id=session_id)


@router.post(
    "/sessions/{session_id}/answer",
    response_model=InterviewTurnResponse,
    summary="Submit a candidate answer and advance the interview",
)
def submit_answer(
    session_id: str,
    request: SubmitAnswerRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InterviewTurnResponse:
    """Save candidate answer, generate acknowledgement + next question (or closing), and advance."""
    return submit_candidate_answer(db=db, session_id=session_id, request=request, settings=settings)


@router.get(
    "/sessions/{session_id}/history",
    response_model=list[InterviewMessageResponse],
    summary="Get ordered conversation history for an interview session",
)
def conversation_history(
    session_id: str,
    db: Session = Depends(get_db),
) -> list[InterviewMessageResponse]:
    """Return ordered conversation messages strictly isolated to this session."""
    return get_session_history(db=db, session_id=session_id)


@router.post(
    "/sessions/{session_id}/pause",
    response_model=InterviewSessionResponse,
    summary="Pause an active interview session",
)
def pause_session(
    session_id: str,
    db: Session = Depends(get_db),
) -> InterviewSessionResponse:
    """Transition IN_PROGRESS -> PAUSED."""
    return pause_interview(db=db, session_id=session_id)


@router.post(
    "/sessions/{session_id}/resume",
    response_model=InterviewSessionResponse,
    summary="Resume a paused interview session",
)
def resume_session(
    session_id: str,
    db: Session = Depends(get_db),
) -> InterviewSessionResponse:
    """Transition PAUSED -> IN_PROGRESS."""
    return resume_interview(db=db, session_id=session_id)


@router.post(
    "/sessions/{session_id}/end",
    response_model=InterviewSessionResponse,
    summary="End or cancel an interview session",
)
def end_session(
    session_id: str,
    request: EndInterviewRequest = EndInterviewRequest(),
    db: Session = Depends(get_db),
) -> InterviewSessionResponse:
    """Transition an active, paused, or created session to COMPLETED or CANCELLED."""
    return end_interview(db=db, session_id=session_id, request=request)


@router.get(
    "/sessions/{session_id}/progress",
    response_model=InterviewProgressResponse,
    summary="Get interview progress metrics",
)
def session_progress(
    session_id: str,
    db: Session = Depends(get_db),
) -> InterviewProgressResponse:
    """Return deterministic question completion progress."""
    return get_interview_progress(db=db, session_id=session_id)
