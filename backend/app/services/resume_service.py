"""GenAI Resume Intelligence service: PDF processing, OpenAI structured extraction, and persistence."""

import uuid
from datetime import datetime, timezone
from typing import Optional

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
    ResumeExtractionError,
)
from backend.app.core.logging import get_logger
from backend.app.models.resume import ResumeRecord
from backend.app.prompts.resume_prompt import (
    RESUME_ANALYSIS_SYSTEM_PROMPT,
    build_resume_analysis_user_prompt,
)
from backend.app.schemas.resume import (
    CandidateProfile,
    ResumeAnalysisResponse,
    ResumeSummaryResponse,
)
from backend.app.services.pdf_service import (
    ExtractedPage,
    PDFExtractionResult,
    compute_sha256,
    extract_text_from_pdf,
    render_pdf_pages_as_png_base64,
    sanitize_filename,
    save_pdf_securely,
    validate_pdf_upload,
)

logger = get_logger("services.resume")


def extract_text_via_openai_vision_ocr(
    file_bytes: bytes,
    settings: Settings,
    client: Optional[OpenAI] = None,
    min_text_chars: int = 80,
) -> PDFExtractionResult:
    """Fallback Vision OCR for scanned/image-only PDFs using PyMuPDF page renders + OpenAI Vision."""
    if client is None and not settings.is_openai_configured:
        raise ConfigurationError(
            "OpenAI API key is required for OCR on scanned/image-only PDFs."
        )

    rendered_pages = render_pdf_pages_as_png_base64(file_bytes, max_pages=5, dpi=180)
    if not rendered_pages:
        raise ResumeExtractionError("The uploaded PDF contains zero pages.")

    active_client = client or OpenAI(api_key=settings.openai_api_key)
    pages: list[ExtractedPage] = []
    page_blocks: list[str] = []
    non_empty_pages = 0

    for page_num, b64_png in rendered_pages:
        try:
            response = active_client.chat.completions.create(
                model=settings.openai_model,
                temperature=0.0,
                max_tokens=2048,
                messages=[
                    {
                        "role": "system",
                        "content": (
                            "You are an exact OCR transcription engine. Transcribe all visible text from "
                            "the resume page image verbatim, preserving headings, bullet points, dates, "
                            "skills, and URLs. Do not invent, summarize, or add commentary."
                        ),
                    },
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": f"Transcribe all visible text on resume page {page_num}."},
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:image/png;base64,{b64_png}", "detail": "high"},
                            },
                        ],
                    },
                ],
            )
        except openai.OpenAIError as exc:
            logger.error("OpenAI Vision OCR failed on page %d: %s", page_num, exc.__class__.__name__)
            raise LLMServiceError(
                "Vision OCR failed while reading the scanned PDF. Please retry.",
                status_code=502,
            ) from exc

        raw_text = (response.choices[0].message.content or "").strip()
        cleaned = "\n".join(line.strip() for line in raw_text.splitlines() if line.strip())
        char_count = len(cleaned)
        if char_count > 0:
            non_empty_pages += 1
            page_blocks.append(f"[Page {page_num} (OCR)]\n{cleaned}")
        pages.append(
            ExtractedPage(
                page_number=page_num,
                text=cleaned,
                char_count=char_count,
                has_images=True,
            )
        )

    combined_text = "\n\n".join(page_blocks)
    total_chars = sum(p.char_count for p in pages)
    if total_chars < min_text_chars:
        raise ResumeExtractionError(
            "Vision OCR could not extract sufficient text from this PDF. Please upload a clearer PDF."
        )

    logger.info("Vision OCR extracted %d chars across %d page(s).", total_chars, len(rendered_pages))
    return PDFExtractionResult(
        page_count=len(rendered_pages),
        non_empty_pages=non_empty_pages,
        total_chars=total_chars,
        pages=pages,
        combined_text=combined_text,
    )


def analyze_text_with_openai(
    extracted_text: str,
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> CandidateProfile:
    """Call OpenAI with structured output parsing to extract a validated CandidateProfile."""
    if not extracted_text or not extracted_text.strip():
        raise LLMServiceError("Cannot analyze empty resume text.", status_code=422)

    if client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to enable GenAI resume analysis."
            )
        client = OpenAI(api_key=settings.openai_api_key)

    user_prompt = build_resume_analysis_user_prompt(extracted_text)

    try:
        completion = client.chat.completions.parse(
            model=settings.openai_model,
            temperature=settings.openai_temperature,
            max_tokens=settings.openai_max_tokens,
            messages=[
                {"role": "system", "content": RESUME_ANALYSIS_SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            response_format=CandidateProfile,
        )
    except openai.RateLimitError as exc:
        logger.warning("OpenAI rate limit error during resume analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI rate limit exceeded. Please wait a moment and try again.",
            status_code=429,
        ) from exc
    except openai.AuthenticationError as exc:
        logger.error("OpenAI authentication error: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
            status_code=401,
        ) from exc
    except (openai.APIConnectionError, openai.APITimeoutError) as exc:
        logger.error("OpenAI connection/timeout error: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unable to reach the OpenAI API. Please check your network and try again.",
            status_code=503,
        ) from exc
    except openai.APIStatusError as exc:
        logger.error("OpenAI API status error (%s): %s", exc.status_code, exc.__class__.__name__)
        raise LLMServiceError(
            f"OpenAI API returned an error (status {exc.status_code}).",
            status_code=502,
        ) from exc
    except Exception as exc:
        logger.error("Unexpected OpenAI error during resume analysis: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unexpected error while communicating with the AI model.",
            status_code=502,
        ) from exc

    if not completion.choices:
        logger.error("OpenAI returned zero choices during resume analysis.")
        raise LLMServiceError(
            "The AI model returned an empty response.",
            status_code=502,
        )

    choice = completion.choices[0]
    message = choice.message

    if getattr(message, "refusal", None):
        logger.warning("OpenAI refused resume analysis request.")
        raise LLMServiceError(
            "The AI model refused to process this document.",
            status_code=422,
        )

    if choice.finish_reason == "length":
        logger.warning("OpenAI response truncated due to max_tokens limit.")
        raise LLMServiceError(
            "The resume analysis response was truncated. Increase OPENAI_MAX_TOKENS and retry.",
            status_code=502,
        )

    parsed = getattr(message, "parsed", None)
    if parsed is None:
        logger.error("OpenAI response did not contain a parsed CandidateProfile.")
        raise LLMServiceError(
            "The AI model returned an incomplete or malformed structured response.",
            status_code=502,
        )

    try:
        return CandidateProfile.model_validate(parsed)
    except ValidationError as exc:
        logger.error("Structured output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError(
            "The AI model output failed schema validation.",
            status_code=502,
        ) from exc


def _to_analysis_response(
    record: ResumeRecord,
    reused_cached_analysis: bool = False,
) -> ResumeAnalysisResponse:
    profile: Optional[CandidateProfile] = None
    if record.structured_profile is not None:
        profile = CandidateProfile.model_validate(record.structured_profile)

    return ResumeAnalysisResponse(
        id=record.id,
        session_id=record.session_id,
        original_filename=record.original_filename,
        file_size_bytes=record.file_size_bytes,
        page_count=record.page_count,
        processing_status=record.processing_status,
        llm_model=record.llm_model,
        created_at=record.created_at,
        processed_at=record.processed_at,
        error_message=record.error_message,
        reused_cached_analysis=reused_cached_analysis,
        structured_profile=profile,
    )


def _find_cached_completed_resume(db: Session, file_sha256: str) -> Optional[ResumeRecord]:
    stmt = (
        select(ResumeRecord)
        .where(
            ResumeRecord.file_sha256 == file_sha256,
            ResumeRecord.processing_status == "completed",
            ResumeRecord.structured_profile.is_not(None),
        )
        .order_by(desc(ResumeRecord.processed_at))
        .limit(1)
    )
    return db.execute(stmt).scalar_one_or_none()


def process_resume_upload(
    db: Session,
    settings: Settings,
    filename: Optional[str],
    file_bytes: bytes,
    session_id: Optional[str] = None,
    force_reanalyze: bool = False,
    openai_client: Optional[OpenAI] = None,
) -> ResumeAnalysisResponse:
    """Validate, extract, analyze, and persist a candidate PDF resume."""
    safe_filename = sanitize_filename(filename)
    validate_pdf_upload(
        filename=safe_filename,
        file_bytes=file_bytes,
        max_size_mb=settings.max_resume_file_size_mb,
    )
    try:
        extraction = extract_text_from_pdf(
            file_bytes=file_bytes,
            min_text_chars=settings.min_resume_text_chars,
        )
    except ResumeExtractionError as exc:
        if getattr(exc, "ocr_eligible", False) and (
            openai_client is not None or settings.is_openai_configured
        ):
            logger.info("Text extraction insufficient; falling back to OpenAI Vision OCR.")
            extraction = extract_text_via_openai_vision_ocr(
                file_bytes=file_bytes,
                settings=settings,
                client=openai_client,
                min_text_chars=settings.min_resume_text_chars,
            )
        else:
            raise

    file_sha256 = compute_sha256(file_bytes)
    resume_id = str(uuid.uuid4())
    stored_path = save_pdf_securely(
        file_bytes=file_bytes,
        storage_dir=settings.resume_storage_dir,
        resume_id=resume_id,
    )

    cached_record = None if force_reanalyze else _find_cached_completed_resume(db, file_sha256)
    if cached_record is not None:
        try:
            validated_cached = CandidateProfile.model_validate(cached_record.structured_profile)
            record = ResumeRecord(
                id=resume_id,
                session_id=session_id,
                original_filename=safe_filename,
                file_path=str(stored_path),
                file_size_bytes=len(file_bytes),
                file_sha256=file_sha256,
                page_count=extraction.page_count,
                extracted_text=extraction.combined_text,
                structured_profile=validated_cached.model_dump(),
                processing_status="completed",
                llm_model=cached_record.llm_model,
                processed_at=datetime.now(timezone.utc),
            )
            db.add(record)
            db.commit()
            db.refresh(record)
            logger.info("Reused cached analysis for resume_id=%s", resume_id)
            return _to_analysis_response(record, reused_cached_analysis=True)
        except ValidationError:
            logger.warning("Cached profile failed validation; running fresh LLM analysis.")
        except SQLAlchemyError as exc:
            db.rollback()
            logger.error("Database error saving cached resume record: %s", exc.__class__.__name__)
            raise DatabaseConnectionError("Failed to save resume record to PostgreSQL.") from exc

    record = ResumeRecord(
        id=resume_id,
        session_id=session_id,
        original_filename=safe_filename,
        file_path=str(stored_path),
        file_size_bytes=len(file_bytes),
        file_sha256=file_sha256,
        page_count=extraction.page_count,
        extracted_text=extraction.combined_text,
        processing_status="extracted",
        llm_model=settings.openai_model,
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Database error creating resume record: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to persist resume metadata to PostgreSQL.") from exc

    try:
        profile = analyze_text_with_openai(
            extracted_text=extraction.combined_text,
            settings=settings,
            client=openai_client,
        )
        record.structured_profile = profile.model_dump()
        record.processing_status = "completed"
        record.error_message = None
        record.processed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(record)
        logger.info("Completed GenAI resume analysis for resume_id=%s", resume_id)
        return _to_analysis_response(record, reused_cached_analysis=False)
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
        logger.error("Database error updating completed resume_id=%s: %s", resume_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to store structured profile in PostgreSQL.") from exc


def list_resumes(
    db: Session,
    session_id: Optional[str] = None,
    limit: int = 25,
) -> list[ResumeSummaryResponse]:
    """List stored resumes ordered from newest to oldest."""
    stmt = select(ResumeRecord).order_by(desc(ResumeRecord.created_at)).limit(limit)
    if session_id:
        stmt = stmt.where(ResumeRecord.session_id == session_id)

    try:
        records = db.execute(stmt).scalars().all()
    except SQLAlchemyError as exc:
        logger.error("Database error listing resumes: %s", exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to query resumes from PostgreSQL.") from exc

    return [
        ResumeSummaryResponse(
            id=r.id,
            session_id=r.session_id,
            original_filename=r.original_filename,
            file_size_bytes=r.file_size_bytes,
            page_count=r.page_count,
            processing_status=r.processing_status,
            llm_model=r.llm_model,
            created_at=r.created_at,
            processed_at=r.processed_at,
        )
        for r in records
    ]


def get_resume_by_id(db: Session, resume_id: str) -> ResumeAnalysisResponse:
    """Retrieve a single stored resume and its structured profile."""
    try:
        record = db.get(ResumeRecord, resume_id)
    except SQLAlchemyError as exc:
        logger.error("Database error fetching resume_id=%s: %s", resume_id, exc.__class__.__name__)
        raise DatabaseConnectionError("Failed to fetch resume from PostgreSQL.") from exc

    if record is None:
        raise MockSarthiError("Resume not found.", status_code=404)

    return _to_analysis_response(record)
