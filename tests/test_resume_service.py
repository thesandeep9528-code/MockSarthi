"""Tests for GenAI Resume Intelligence service, schema grounding, and API routes."""

from types import SimpleNamespace

import pymupdf
import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, LLMServiceError
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    PersonalInformation,
    ProjectItem,
    SkillsProfile,
)
from backend.app.services.resume_service import analyze_text_with_openai


def _make_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    if text:
        page.insert_text((50, 50), text, fontsize=11)
    data = doc.tobytes()
    doc.close()
    return data


def _mock_openai_client(parsed_profile=None, finish_reason="stop", refusal=None, error=None):
    class _FakeCompletions:
        def parse(self, **kwargs):
            if error is not None:
                raise error
            message = SimpleNamespace(parsed=parsed_profile, refusal=refusal)
            choice = SimpleNamespace(message=message, finish_reason=finish_reason)
            return SimpleNamespace(choices=[choice])

    return SimpleNamespace(chat=SimpleNamespace(completions=_FakeCompletions()))


def test_missing_openai_api_key_raises_configuration_error() -> None:
    settings = Settings(openai_api_key="your_openai_api_key_here")
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY is not configured"):
        analyze_text_with_openai("[Page 1]\nSample resume text.", settings=settings)


def test_structured_profile_allows_missing_personal_and_incomplete_education() -> None:
    profile = CandidateProfile(
        personal_information=PersonalInformation(full_name=None, email=None),
        education=[
            EducationItem(
                degree="B.Tech CSE",
                institution="State Engineering College",
                graduation_year=None,
                cgpa_or_percentage=None,
                source_page=1,
            )
        ],
        skills=SkillsProfile(programming_languages=["Python"], soft_skills=[]),
        projects=[
            ProjectItem(project_name="Project A", technologies_used=["Python"], source_page=1),
            ProjectItem(project_name="Project B", technologies_used=["FastAPI"], source_page=1),
        ],
        extraction_notes=["Personal contact details and graduation year were not present in resume."],
    )
    client = _mock_openai_client(parsed_profile=profile)
    settings = Settings(openai_api_key="sk-test-key")

    result = analyze_text_with_openai("[Page 1]\nB.Tech CSE at State Engineering College.", settings, client=client)
    assert result.personal_information.full_name is None
    assert result.education[0].graduation_year is None
    assert len(result.projects) == 2
    assert result.skills.soft_skills == []


def test_openai_error_handling_rate_limit_refusal_and_truncation() -> None:
    settings = Settings(openai_api_key="sk-test-key")

    req = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    resp = httpx.Response(429, request=req)
    rate_limit_err = openai.RateLimitError("rate limit", response=resp, body=None)

    with pytest.raises(LLMServiceError, match="rate limit"):
        analyze_text_with_openai("text", settings, client=_mock_openai_client(error=rate_limit_err))

    with pytest.raises(LLMServiceError, match="refused"):
        analyze_text_with_openai("text", settings, client=_mock_openai_client(refusal="Cannot parse"))

    with pytest.raises(LLMServiceError, match="truncated"):
        analyze_text_with_openai("text", settings, client=_mock_openai_client(finish_reason="length"))

    with pytest.raises(LLMServiceError, match="incomplete or malformed"):
        analyze_text_with_openai("text", settings, client=_mock_openai_client(parsed_profile=None))


def test_upload_endpoint_rejects_invalid_and_image_only_pdfs(client: TestClient) -> None:
    bad_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("not_a_pdf.pdf", b"hello world", "application/pdf")},
    )
    assert bad_resp.status_code == 400
    assert "not a valid PDF" in bad_resp.json()["detail"]

    empty_pdf = _make_pdf_bytes("")
    ocr_resp = client.post(
        "/api/v1/resumes/upload",
        files={"file": ("scanned.pdf", empty_pdf, "application/pdf")},
    )
    assert ocr_resp.status_code == 422
    assert "OCR support is not available yet" in ocr_resp.json()["detail"]


def test_vision_ocr_fallback_for_image_only_pdf(monkeypatch) -> None:
    """Verify scanned/image-only PDFs automatically fall back to Vision OCR."""
    doc = pymupdf.open()
    page = doc.new_page()
    # Draw a rectangle + insert a tiny PNG pixmap so the page is visually non-blank with 0 text
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 120, 40), 0)
    pix.set_rect(pix.irect, (200, 200, 200))
    page.insert_image(pymupdf.Rect(50, 50, 170, 90), pixmap=pix)
    image_pdf_bytes = doc.tobytes()
    doc.close()

    from backend.app.services.resume_service import extract_text_via_openai_vision_ocr

    class _FakeChoice:
        def __init__(self, text: str) -> None:
            self.message = SimpleNamespace(content=text)

    class _FakeResp:
        def __init__(self, text: str) -> None:
            self.choices = [_FakeChoice(text)]

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=lambda **kwargs: _FakeResp(
                    "Sandeep Kumar\nSkills: Python, FastAPI, PostgreSQL, Machine Learning, SQL\n"
                    "Project: MockSarthi AI Interview Companion built with FastAPI and Streamlit."
                )
            )
        )
    )
    settings = Settings(openai_api_key="sk-test-valid")
    res = extract_text_via_openai_vision_ocr(
        file_bytes=image_pdf_bytes,
        settings=settings,
        client=fake_client,
        min_text_chars=80,
    )
    assert res.page_count == 1
    assert res.total_chars >= 80
    assert "[Page 1 (OCR)]" in res.combined_text
    assert "FastAPI" in res.combined_text
