"""Modular Multi-Round Company Hiring Simulation Service.

Wraps the existing Phase 4 Question Generation, Phase 5 Shared Interview Controller,
and Phase 6 Evaluation records without creating a competing interview engine.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional

from openai import OpenAI
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.core.exceptions import MockSarthiError
from backend.app.core.logging import get_logger
from backend.app.models.evaluation import AnswerEvaluationRecord
from backend.app.models.hiring_drive import HiringDriveRecord, HiringRoundRecord
from backend.app.models.interview import InterviewSessionRecord
from backend.app.models.job_description import JobDescriptionAnalysisRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.hiring_drive import (
    AdvanceRoundResponse,
    CreateHiringDriveRequest,
    HiringDriveReportResponse,
    HiringDriveResponse,
    HiringRoundView,
    StartRoundResponse,
)
from backend.app.schemas.interview import CreateInterviewSessionRequest
from backend.app.schemas.question import QuestionGenerationRequest
from backend.app.services.interview.controller import (
    create_interview_session,
    get_interview_session,
    start_interview,
)
from backend.app.services.question_service import generate_question_set

logger = get_logger("services.hiring_drive")

DEFAULT_HIRING_ROUNDS: list[dict[str, str | int]] = [
    {
        "round_number": 1,
        "round_name": "Online Assessment",
        "round_category": "Coding",
        "round_focus": "DSA, coding logic, edge cases, and algorithmic problem-solving",
        "duration_minutes": 20,
    },
    {
        "round_number": 2,
        "round_name": "Technical Interview 1",
        "round_category": "Technical",
        "round_focus": "Core CS, Python, SQL, DBMS, OOP, and backend fundamentals",
        "duration_minutes": 20,
    },
    {
        "round_number": 3,
        "round_name": "Generative AI Technical Interview",
        "round_category": "Technical",
        "round_focus": "LLMs, prompt engineering, RAG, embeddings, evaluation, and GenAI architecture",
        "duration_minutes": 20,
    },
    {
        "round_number": 4,
        "round_name": "Project Deep Dive",
        "round_category": "Project-Based",
        "round_focus": "Resume project architecture, trade-offs, debugging, scalability, and ownership",
        "duration_minutes": 20,
    },
    {
        "round_number": 5,
        "round_name": "HR and Managerial Interview",
        "round_category": "Behavioral",
        "round_focus": "Leadership, teamwork, conflict resolution, role motivation, and STAR responses",
        "duration_minutes": 15,
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_round_view(r: HiringRoundRecord) -> HiringRoundView:
    return HiringRoundView(
        id=r.id,
        round_number=r.round_number,
        round_name=r.round_name,
        round_category=r.round_category,
        round_focus=r.round_focus,
        communication_mode=r.communication_mode,
        question_count=r.question_count,
        duration_minutes=r.duration_minutes,
        question_set_id=r.question_set_id,
        interview_session_id=r.interview_session_id,
        status=r.status,  # type: ignore[arg-type]
        round_score=r.round_score,
        round_passed=r.round_passed,
        summary=r.summary,
        started_at=r.started_at,
        completed_at=r.completed_at,
    )


def _to_drive_response(drive: HiringDriveRecord) -> HiringDriveResponse:
    return HiringDriveResponse(
        id=drive.id,
        candidate_session_id=drive.candidate_session_id,
        resume_id=drive.resume_id,
        jd_analysis_id=drive.jd_analysis_id,
        company_name=drive.company_name,
        target_role=drive.target_role,
        communication_mode=drive.communication_mode,
        difficulty=drive.difficulty,
        feedback_mode=drive.feedback_mode,
        enable_followups=drive.enable_followups,
        status=drive.status,  # type: ignore[arg-type]
        current_round_number=drive.current_round_number,
        overall_score=drive.overall_score,
        hiring_decision=drive.hiring_decision,
        rounds=[_to_round_view(r) for r in sorted(drive.rounds, key=lambda x: x.round_number)],
        created_at=drive.created_at,
        completed_at=drive.completed_at,
    )


def _get_drive_owned_or_403(
    db: Session,
    drive_id: str,
    candidate_session_id: str,
) -> HiringDriveRecord:
    drive = db.get(HiringDriveRecord, drive_id)
    if drive is None:
        raise MockSarthiError("Hiring simulation drive not found.", status_code=404)
    if drive.candidate_session_id != candidate_session_id:
        raise MockSarthiError("Access denied for this hiring simulation drive.", status_code=403)
    return drive


def create_hiring_drive(
    db: Session,
    request: CreateHiringDriveRequest,
) -> HiringDriveResponse:
    """Create a 5-round company hiring simulation anchored to a saved resume."""
    resume = db.get(ResumeRecord, request.resume_id)
    if resume is None:
        raise MockSarthiError("Selected resume was not found.", status_code=404)
    if resume.processing_status != "completed":
        raise MockSarthiError("Selected resume has not completed AI analysis yet.", status_code=422)

    if request.jd_analysis_id:
        jd = db.get(JobDescriptionAnalysisRecord, request.jd_analysis_id)
        if jd is None:
            raise MockSarthiError("Selected job description analysis was not found.", status_code=404)

    has_projects = bool(
        isinstance(resume.structured_profile, dict)
        and (resume.structured_profile.get("projects") or [])
    )

    drive_id = str(uuid.uuid4())
    drive = HiringDriveRecord(
        id=drive_id,
        candidate_session_id=request.candidate_session_id,
        resume_id=request.resume_id,
        jd_analysis_id=request.jd_analysis_id,
        company_name=request.company_name.strip(),
        target_role=request.target_role.strip(),
        communication_mode=request.communication_mode,
        difficulty=request.difficulty,
        feedback_mode=request.feedback_mode,
        enable_followups=request.enable_followups,
        status="CREATED",
        current_round_number=1,
        hiring_decision="Pending",
    )

    rounds: list[HiringRoundRecord] = []
    for cfg in DEFAULT_HIRING_ROUNDS:
        r_num = int(cfg["round_number"])
        cat = str(cfg["round_category"])
        if cat == "Project-Based" and not has_projects:
            cat = "Scenario-Based"
        round_mode = (
            request.communication_mode
            if r_num == 1
            else (request.interview_rounds_mode or request.communication_mode)
        )
        rounds.append(
            HiringRoundRecord(
                id=str(uuid.uuid4()),
                drive_id=drive_id,
                candidate_session_id=request.candidate_session_id,
                round_number=r_num,
                round_name=str(cfg["round_name"]),
                round_category=cat,
                round_focus=str(cfg["round_focus"]),
                communication_mode=round_mode,
                question_count=request.questions_per_round,
                duration_minutes=int(cfg["duration_minutes"]),
                status="READY" if r_num == 1 else "LOCKED",
            )
        )
    drive.rounds = rounds
    db.add(drive)
    db.commit()
    db.refresh(drive)
    return _to_drive_response(drive)


def list_hiring_drives(
    db: Session,
    candidate_session_id: str,
    limit: int = 20,
) -> list[HiringDriveResponse]:
    rows = db.execute(
        select(HiringDriveRecord)
        .where(HiringDriveRecord.candidate_session_id == candidate_session_id)
        .order_by(desc(HiringDriveRecord.created_at))
        .limit(limit)
    ).scalars().all()
    return [_to_drive_response(d) for d in rows]


def get_hiring_drive(
    db: Session,
    drive_id: str,
    candidate_session_id: str,
) -> HiringDriveResponse:
    drive = _get_drive_owned_or_403(db, drive_id, candidate_session_id)
    return _to_drive_response(drive)


def start_or_resume_round(
    db: Session,
    settings: Settings,
    drive_id: str,
    round_number: int,
    candidate_session_id: str,
    communication_mode: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> StartRoundResponse:
    """Start (or resume) a round using the existing Phase 4 + Phase 5 interview engine."""
    drive = _get_drive_owned_or_403(db, drive_id, candidate_session_id)
    target_round = next((r for r in drive.rounds if r.round_number == round_number), None)
    if target_round is None:
        raise MockSarthiError(f"Round {round_number} not found in this hiring drive.", status_code=404)
    if target_round.status == "LOCKED":
        raise MockSarthiError(
            f"Round {round_number} ({target_round.round_name}) is locked. Complete previous round first.",
            status_code=409,
        )
    if target_round.status == "COMPLETED":
        raise MockSarthiError(
            f"Round {round_number} ({target_round.round_name}) is already completed.",
            status_code=409,
        )

    # If already has an active interview session, return it safely without interrupting media/session
    if target_round.interview_session_id:
        sess = get_interview_session(
            db, target_round.interview_session_id, candidate_session_id=candidate_session_id
        )
        return StartRoundResponse(
            drive=_to_drive_response(drive),
            round=_to_round_view(target_round),
            session=sess,
            initial_turn=None,
        )

    mode = communication_mode or target_round.communication_mode or drive.communication_mode
    round_role_context = (
        f"{drive.target_role} — {target_round.round_name} ({target_round.round_focus})"
    )[:200]

    qset = generate_question_set(
        db=db,
        settings=settings,
        request=QuestionGenerationRequest(
            resume_id=drive.resume_id,
            jd_analysis_id=drive.jd_analysis_id,
            target_role=round_role_context,
            category=target_round.round_category,  # type: ignore[arg-type]
            difficulty=drive.difficulty,  # type: ignore[arg-type]
            question_count=target_round.question_count,
            duration_minutes=target_round.duration_minutes,
            candidate_session_id=candidate_session_id,
        ),
        openai_client=openai_client,
    )

    session_resp = create_interview_session(
        db=db,
        request=CreateInterviewSessionRequest(
            question_set_id=qset.id,
            communication_mode=mode,  # type: ignore[arg-type]
            candidate_session_id=candidate_session_id,
            enable_followups=drive.enable_followups,
            feedback_mode=drive.feedback_mode,  # type: ignore[arg-type]
        ),
    )
    initial_turn = start_interview(
        db=db,
        session_id=session_resp.id,
        settings=settings,
        openai_client=openai_client,
    )
    refreshed_sess = get_interview_session(
        db, session_resp.id, candidate_session_id=candidate_session_id
    )

    target_round.question_set_id = qset.id
    target_round.interview_session_id = session_resp.id
    target_round.communication_mode = mode
    target_round.status = "IN_PROGRESS"
    target_round.started_at = _utcnow()
    drive.status = "IN_PROGRESS"
    drive.current_round_number = round_number
    db.commit()
    db.refresh(drive)
    db.refresh(target_round)

    return StartRoundResponse(
        drive=_to_drive_response(drive),
        round=_to_round_view(target_round),
        session=refreshed_sess,
        initial_turn=initial_turn,
    )


def sync_and_advance_round(
    db: Session,
    drive_id: str,
    round_number: int,
    candidate_session_id: str,
    passing_threshold: float = 55.0,
) -> AdvanceRoundResponse:
    """Compute round score from Phase 6 evaluations once session completes and unlock next round."""
    drive = _get_drive_owned_or_403(db, drive_id, candidate_session_id)
    target_round = next((r for r in drive.rounds if r.round_number == round_number), None)
    if target_round is None:
        raise MockSarthiError(f"Round {round_number} not found.", status_code=404)
    if not target_round.interview_session_id:
        raise MockSarthiError(f"Round {round_number} has not been started yet.", status_code=409)

    sess = db.get(InterviewSessionRecord, target_round.interview_session_id)
    if sess is None:
        raise MockSarthiError("Linked interview session not found.", status_code=404)
    if sess.status != "COMPLETED":
        raise MockSarthiError(
            f"Complete the active interview for Round {round_number} before advancing (current status: {sess.status}).",
            status_code=409,
        )

    if target_round.status != "COMPLETED":
        evals = db.execute(
            select(AnswerEvaluationRecord).where(
                AnswerEvaluationRecord.session_id == sess.id,
                AnswerEvaluationRecord.evaluation_status == "completed",
            )
        ).scalars().all()
        valid_scores = [float(e.overall_score) for e in evals if e.overall_score is not None]
        avg_score = round(sum(valid_scores) / len(valid_scores), 1) if valid_scores else None
        passed = bool(avg_score is not None and avg_score >= passing_threshold)

        target_round.round_score = avg_score
        target_round.round_passed = passed
        target_round.status = "COMPLETED"
        target_round.completed_at = _utcnow()
        target_round.summary = (
            f"Evaluated {len(valid_scores)} answer(s); average score {avg_score:.1f}/100."
            if avg_score is not None
            else "Session completed with no numeric evaluations."
        )

    next_round = next((r for r in drive.rounds if r.round_number == round_number + 1), None)
    if next_round is not None:
        if next_round.status == "LOCKED":
            next_round.status = "READY"
        drive.current_round_number = next_round.round_number
        msg = f"Round {round_number} completed. Round {next_round.round_number} ({next_round.round_name}) is now unlocked."
    else:
        completed_scores = [
            float(r.round_score)
            for r in drive.rounds
            if r.status == "COMPLETED" and r.round_score is not None
        ]
        overall = round(sum(completed_scores) / len(completed_scores), 1) if completed_scores else None
        drive.overall_score = overall
        if overall is None:
            drive.hiring_decision = "Insufficient Evidence"
        elif overall >= 80.0:
            drive.hiring_decision = "Strong Hire"
        elif overall >= 65.0:
            drive.hiring_decision = "Hire"
        elif overall >= 50.0:
            drive.hiring_decision = "Hold"
        else:
            drive.hiring_decision = "No Hire"
        drive.status = "COMPLETED"
        drive.completed_at = _utcnow()
        msg = f"All 5 rounds completed! Overall simulation decision: {drive.hiring_decision}."

    db.commit()
    db.refresh(drive)
    db.refresh(target_round)
    if next_round is not None:
        db.refresh(next_round)

    return AdvanceRoundResponse(
        drive=_to_drive_response(drive),
        completed_round=_to_round_view(target_round),
        next_round=_to_round_view(next_round) if next_round else None,
        message=msg,
    )


def get_hiring_drive_report(
    db: Session,
    drive_id: str,
    candidate_session_id: str,
) -> HiringDriveReportResponse:
    drive = _get_drive_owned_or_403(db, drive_id, candidate_session_id)
    rounds = [_to_round_view(r) for r in sorted(drive.rounds, key=lambda x: x.round_number)]
    completed_count = sum(1 for r in rounds if r.status == "COMPLETED")
    return HiringDriveReportResponse(
        drive_id=drive.id,
        company_name=drive.company_name,
        target_role=drive.target_role,
        status=drive.status,  # type: ignore[arg-type]
        completed_rounds=completed_count,
        total_rounds=len(rounds),
        overall_score=drive.overall_score,
        hiring_decision=drive.hiring_decision,
        rounds=rounds,
    )
