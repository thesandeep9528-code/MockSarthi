"""PDF validation, secure storage, and PyMuPDF text extraction service."""

import base64
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from backend.app.core.exceptions import ResumeExtractionError, ResumeValidationError
from backend.app.core.logging import get_logger

logger = get_logger("services.pdf")

PDF_MAGIC_HEADER = b"%PDF-"


@dataclass
class ExtractedPage:
    """Extracted text content for a single PDF page."""

    page_number: int
    text: str
    char_count: int
    has_images: bool


@dataclass
class PDFExtractionResult:
    """Result of extracting text across all pages of a PDF."""

    page_count: int
    non_empty_pages: int
    total_chars: int
    pages: list[ExtractedPage]
    combined_text: str


def sanitize_filename(filename: str | None) -> str:
    """Sanitize an uploaded filename to strip directory paths and unsafe characters."""
    if not filename:
        return "resume.pdf"
    base_name = Path(filename).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base_name).strip("._")
    return cleaned or "resume.pdf"


def compute_sha256(file_bytes: bytes) -> str:
    """Return SHA-256 hex digest of raw file bytes."""
    return hashlib.sha256(file_bytes).hexdigest()


def validate_pdf_upload(
    filename: str | None,
    file_bytes: bytes,
    max_size_mb: int = 10,
) -> None:
    """Validate uploaded PDF size, non-emptiness, and magic bytes."""
    if not file_bytes:
        raise ResumeValidationError("Uploaded file is empty.")

    max_bytes = max_size_mb * 1024 * 1024
    if len(file_bytes) > max_bytes:
        raise ResumeValidationError(
            f"File size exceeds the maximum allowed limit of {max_size_mb} MB."
        )

    # Validate actual PDF signature rather than trusting file extension alone.
    if not file_bytes.lstrip().startswith(PDF_MAGIC_HEADER):
        raise ResumeValidationError(
            "Invalid file format. The uploaded file is not a valid PDF document."
        )

    if filename and not filename.lower().endswith(".pdf"):
        logger.info("Uploaded valid PDF bytes with non-.pdf filename extension.")


def extract_text_from_pdf(
    file_bytes: bytes,
    min_text_chars: int = 80,
) -> PDFExtractionResult:
    """Extract page-tagged text from a text-based PDF using PyMuPDF."""
    try:
        doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    except Exception as exc:
        logger.warning("PyMuPDF failed to open uploaded PDF: %s", exc.__class__.__name__)
        raise ResumeExtractionError(
            "The uploaded PDF appears to be malformed or corrupted."
        ) from exc

    try:
        if doc.needs_pass:
            raise ResumeExtractionError(
                "Password-protected PDFs are not supported. Please upload an unlocked PDF."
            )

        if doc.page_count == 0:
            raise ResumeExtractionError("The uploaded PDF contains zero pages.")

        pages: list[ExtractedPage] = []
        page_blocks: list[str] = []
        any_images = False
        any_drawings = False
        non_empty_pages = 0

        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            raw_text = page.get_text("text") or ""
            cleaned_text = "\n".join(
                line.strip() for line in raw_text.splitlines() if line.strip()
            )
            has_images = len(page.get_images(full=False)) > 0
            if has_images:
                any_images = True
            if not any_drawings and len(page.get_drawings()) > 0:
                any_drawings = True

            char_count = len(cleaned_text)
            if char_count > 0:
                non_empty_pages += 1
                page_blocks.append(f"[Page {idx + 1}]\n{cleaned_text}")

            pages.append(
                ExtractedPage(
                    page_number=idx + 1,
                    text=cleaned_text,
                    char_count=char_count,
                    has_images=has_images,
                )
            )

        combined_text = "\n\n".join(page_blocks)
        total_chars = sum(p.char_count for p in pages)

        if total_chars < min_text_chars:
            if any_images or total_chars == 0:
                err = ResumeExtractionError(
                    "No sufficient extractable text was found in this PDF. "
                    "Scanned or image-only PDFs are not supported because OCR support is not available yet."
                )
                setattr(err, "ocr_eligible", bool(any_images or any_drawings))
                raise err
            err = ResumeExtractionError(
                "The uploaded PDF does not contain enough extractable text for resume analysis."
            )
            setattr(err, "ocr_eligible", bool(any_images or any_drawings))
            raise err

        return PDFExtractionResult(
            page_count=doc.page_count,
            non_empty_pages=non_empty_pages,
            total_chars=total_chars,
            pages=pages,
            combined_text=combined_text,
        )
    finally:
        doc.close()


def render_pdf_pages_as_png_base64(
    file_bytes: bytes,
    max_pages: int = 5,
    dpi: int = 180,
) -> list[tuple[int, str]]:
    """Render PDF pages to base64-encoded PNGs for Vision OCR fallback."""
    doc = pymupdf.open(stream=file_bytes, filetype="pdf")
    try:
        rendered: list[tuple[int, str]] = []
        limit = min(doc.page_count, max_pages)
        for idx in range(limit):
            page = doc.load_page(idx)
            pix = page.get_pixmap(dpi=dpi)
            b64 = base64.b64encode(pix.tobytes("png")).decode("ascii")
            rendered.append((idx + 1, b64))
        return rendered
    finally:
        doc.close()


def save_pdf_securely(file_bytes: bytes, storage_dir: Path, resume_id: str) -> Path:
    """Persist validated PDF bytes to local storage using a UUID-based filename."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    target_path = (storage_dir / f"{resume_id}.pdf").resolve()
    target_path.write_bytes(file_bytes)
    return target_path
