"""Question Sequencing Service: deterministic ordering and completion tracking."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models.interview import InterviewAnswerRecord, InterviewSessionRecord
from backend.app.models.question import GeneratedQuestionRecord
from backend.app.schemas.question import CandidateQuestionView, CodingProblemSpec


def get_ordered_questions(db: Session, question_set_id: str) -> list[GeneratedQuestionRecord]:
    """Return questions for a Phase 4 question set in their configured order."""
    stmt = (
        select(GeneratedQuestionRecord)
        .where(GeneratedQuestionRecord.question_set_id == question_set_id)
        .order_by(GeneratedQuestionRecord.order_index)
    )
    return list(db.execute(stmt).scalars().all())


def get_answered_question_ids(db: Session, session_id: str) -> set[str]:
    """Return the set of question IDs already answered in this session."""
    stmt = select(InterviewAnswerRecord.question_id).where(
        InterviewAnswerRecord.session_id == session_id
    )
    return set(db.execute(stmt).scalars().all())


def get_active_question(
    db: Session,
    session_record: InterviewSessionRecord,
) -> GeneratedQuestionRecord | None:
    """Return the currently active question based on current_question_position (1-based)."""
    if session_record.current_question_position <= 0:
        return None

    questions = get_ordered_questions(db, session_record.question_set_id)
    idx = session_record.current_question_position - 1
    if 0 <= idx < len(questions):
        return questions[idx]
    return None


def get_next_question(
    db: Session,
    session_record: InterviewSessionRecord,
) -> GeneratedQuestionRecord | None:
    """Return the next unanswered question in sequence, or None if interview is finished."""
    questions = get_ordered_questions(db, session_record.question_set_id)
    answered_ids = get_answered_question_ids(db, session_record.id)
    next_pos = session_record.current_question_position + 1

    for q in questions:
        if q.order_index >= next_pos and q.id not in answered_ids:
            return q
    return None


def to_candidate_question_view(question: GeneratedQuestionRecord) -> CandidateQuestionView:
    """Convert ORM question to candidate-safe view (never exposes interviewer_guidance)."""
    return CandidateQuestionView(
        id=question.id,
        order_index=question.order_index,
        question_text=question.question_text,
        category=question.category,
        subcategory=question.subcategory,
        difficulty=question.difficulty,
        question_type=question.question_type,
        related_skill=question.related_skill,
        related_concept=question.related_concept,
        source_context=question.source_context,
        source_evidence=question.source_evidence,
        estimated_time_minutes=question.estimated_time_minutes,
        coding_spec=(
            CodingProblemSpec.model_validate(question.coding_spec)
            if question.coding_spec
            else None
        ),
    )
