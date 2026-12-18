"""Tests for PDF validation, security, and PyMuPDF text extraction (Phase 2)."""

import pymupdf
import pytest

from backend.app.core.exceptions import ResumeExtractionError, ResumeValidationError
from backend.app.services.pdf_service import (
    extract_text_from_pdf,
    sanitize_filename,
    validate_pdf_upload,
)


def _make_pdf(pages_text: list[str]) -> bytes:
    """Create a real in-memory text-based PDF using PyMuPDF."""
    doc = pymupdf.open()
    for text in pages_text:
        page = doc.new_page()
        if text:
            page.insert_text((50, 50), text, fontsize=11)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_image_only_pdf() -> bytes:
    """Create a real PDF containing an image Pixmap and zero text."""
    doc = pymupdf.open()
    page = doc.new_page()
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    pix.set_rect(pix.irect, (200, 200, 200))
    page.insert_image(pymupdf.Rect(50, 50, 150, 150), pixmap=pix)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_normal_technical_resume_extraction() -> None:
    pdf_bytes = _make_pdf([
        "Aarav Sharma\naarav@example.com | +91-9876543210 | Bengaluru\n"
        "Skills: Python, FastAPI, PostgreSQL, SQLAlchemy, Docker\n"
        "Education: B.Tech Computer Science, NIT Trichy, 2025, CGPA: 8.7\n"
        "Projects: MockSarthi - AI Interview Companion built with FastAPI and Streamlit."
    ])
    validate_pdf_upload("aarav_resume.pdf", pdf_bytes, max_size_mb=10)
    result = extract_text_from_pdf(pdf_bytes)

    assert result.page_count == 1
    assert result.non_empty_pages == 1
    assert "[Page 1]" in result.combined_text
    assert "FastAPI" in result.combined_text


def test_multi_project_and_multi_section_skills_extraction() -> None:
    pdf_bytes = _make_pdf([
        "Summary: Experienced in Python and SQL.\n"
        "Technical Skills: FastAPI, React, PostgreSQL\n"
        "Projects:\n"
        "1. SmartQueue: Distributed task queue using Redis and Python.\n"
        "2. CodeLens: Static analyzer using AST and TypeScript.",
        "Additional Skills: Docker, GitHub Actions\n"
        "Experience: Backend Intern at Acme Corp (May 2024 - Jul 2024)",
    ])
    result = extract_text_from_pdf(pdf_bytes)

    assert result.page_count == 2
    assert result.non_empty_pages == 2
    assert "[Page 1]" in result.combined_text
    assert "[Page 2]" in result.combined_text
    assert "SmartQueue" in result.combined_text
    assert "CodeLens" in result.combined_text
    assert "Docker" in result.combined_text


def test_unusually_long_resume_with_empty_page() -> None:
    pages = [f"Page {i} technical experience and project details in Python and PostgreSQL." * 4 for i in range(1, 6)]
    pages.insert(2, "")  # Empty page in the middle
    pdf_bytes = _make_pdf(pages)

    result = extract_text_from_pdf(pdf_bytes)
    assert result.page_count == 6
    assert result.non_empty_pages == 5
    assert "[Page 1]" in result.combined_text
    assert "[Page 6]" in result.combined_text


def test_invalid_pdf_fake_extension_and_corrupted_bytes() -> None:
    with pytest.raises(ResumeValidationError, match="empty"):
        validate_pdf_upload("empty.pdf", b"", max_size_mb=10)

    with pytest.raises(ResumeValidationError, match="not a valid PDF"):
        validate_pdf_upload("fake.pdf", b"This is plain text pretending to be a PDF", max_size_mb=10)

    corrupted = b"%PDF-1.4\n%corrupted-binary-garbage"
    validate_pdf_upload("corrupted.pdf", corrupted, max_size_mb=10)
    with pytest.raises(ResumeExtractionError, match="malformed or corrupted"):
        extract_text_from_pdf(corrupted)


def test_oversized_pdf_rejected() -> None:
    fake_large = b"%PDF-1.4\n" + (b"A" * (2 * 1024 * 1024))
    with pytest.raises(ResumeValidationError, match="maximum allowed limit"):
        validate_pdf_upload("large.pdf", fake_large, max_size_mb=1)


def test_empty_and_image_only_pdf_rejected_with_ocr_message() -> None:
    blank_pdf = _make_pdf([""])
    with pytest.raises(ResumeExtractionError, match="OCR support is not available yet"):
        extract_text_from_pdf(blank_pdf)

    image_only_pdf = _make_image_only_pdf()
    with pytest.raises(ResumeExtractionError, match="OCR support is not available yet"):
        extract_text_from_pdf(image_only_pdf)


def test_sanitize_filename_prevents_path_traversal() -> None:
    assert sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert sanitize_filename("my resume (final).pdf") == "my_resume__final_.pdf"
    assert sanitize_filename(None) == "resume.pdf"
