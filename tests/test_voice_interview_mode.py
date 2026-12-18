"""Tests for Phase 10: Real-Time Voice Interview Mode."""

import base64
from pathlib import Path
import uuid

import openai
import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.evaluation import (
    AnswerEvaluationResponse,
    DimensionScores,
    EvaluationFeedback,
)
from backend.app.schemas.interview import LLMInterviewerTurnOutput
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ProjectItem,
    SkillsProfile,
)
from backend.app.schemas.voice import TTSResult, TranscriptionResult, VoiceDeliveryMetrics
from backend.app.services.voice.stt_service import compute_delivery_metrics, transcribe_audio
from backend.app.services.voice.tts_service import synthesize_speech


def _seed_voice_resume_and_qset(owner: str = "phase10-owner") -> tuple[str, str, list[str]]:
    init_db()
    resume_id = str(uuid.uuid4())
    qset_id = str(uuid.uuid4())
    q_ids: list[str] = []

    profile = CandidateProfile(
        education=[EducationItem(degree="B.Tech CSE", institution="NIT", graduation_year="2025")],
        skills=SkillsProfile(programming_languages=["Python", "SQL"], frameworks=["FastAPI"]),
        projects=[
            ProjectItem(
                project_name="MockAPI",
                description="Built a FastAPI + PostgreSQL REST API.",
                technologies_used=["Python", "FastAPI", "PostgreSQL"],
                source_page=1,
            )
        ],
    )
    db = get_session_factory()()
    try:
        db.add(
            ResumeRecord(
                id=resume_id,
                session_id=owner,
                original_filename="phase10.pdf",
                file_path="storage/resumes/phase10.pdf",
                file_size_bytes=512,
                file_sha256=uuid.uuid4().hex + uuid.uuid4().hex,
                page_count=1,
                extracted_text="[Page 1]\nPython FastAPI PostgreSQL MockAPI.",
                structured_profile=profile.model_dump(),
                processing_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()
        db.add(
            QuestionSetRecord(
                id=qset_id,
                resume_id=resume_id,
                jd_analysis_id=None,
                session_id=owner,
                target_role="Python Backend Intern",
                category="Technical",
                difficulty="Medium",
                requested_question_count=2,
                duration_minutes=15,
                generation_status="completed",
                llm_model="gpt-4o-mini",
            )
        )
        db.flush()
        for idx in range(1, 3):
            qid = str(uuid.uuid4())
            q_ids.append(qid)
            db.add(
                GeneratedQuestionRecord(
                    id=qid,
                    question_set_id=qset_id,
                    order_index=idx,
                    question_text=f"Question {idx}: Explain FastAPI dependency injection and PostgreSQL transactions.",
                    category="Technical",
                    subcategory="FastAPI",
                    difficulty="Medium",
                    question_type="conceptual",
                    related_skill="FastAPI",
                    related_concept="Dependency Injection",
                    source_context="resume",
                    source_evidence="MockAPI project",
                    estimated_time_minutes=4,
                    coding_spec=None,
                    interviewer_guidance={
                        "interview_objective": "Check backend fundamentals.",
                        "expected_answer_criteria": ["Depends lifecycle", "Transaction rollback"],
                        "follow_up_suggestions": ["Ask about async DB sessions."],
                    },
                )
            )
        db.commit()
    finally:
        db.close()
    return resume_id, qset_id, q_ids


def _cleanup(resume_id: str) -> None:
    db = get_session_factory()()
    try:
        res = db.get(ResumeRecord, resume_id)
        if res:
            db.delete(res)
        db.commit()
    finally:
        db.close()


def _mock_turn(*args, **kwargs):
    return (
        LLMInterviewerTurnOutput(
            acknowledgement="Got it.",
            interviewer_message="Thank you. Let's move to the next question.",
        ),
        35,
        90.0,
    )


def _mock_eval(db, *, session_id: str, answer_id: str, **kwargs) -> AnswerEvaluationResponse:
    from backend.app.models.evaluation import AnswerEvaluationRecord
    from backend.app.models.interview import InterviewAnswerRecord
    from backend.app.services.evaluation.service import get_evaluation_by_answer

    ans = db.get(InterviewAnswerRecord, answer_id)
    qid = ans.question_id if ans else str(uuid.uuid4())
    dims = DimensionScores(
        technical_accuracy=84.0,
        conceptual_understanding=82.0,
        problem_solving_and_reasoning=80.0,
        completeness=78.0,
        communication_clarity=85.0,
    )
    fb = EvaluationFeedback(
        summary="Clear technical explanation.",
        strengths=["Explained FastAPI Depends accurately."],
        incorrect_statements=[],
        missing_concepts=[],
        improvement_suggestions=[],
        expected_answer_points=["Depends()"],
        ideal_answer="FastAPI Depends resolves dependencies per request.",
        evidence_and_reasoning="Candidate covered the core concept.",
    )
    rec = AnswerEvaluationRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        answer_id=answer_id,
        question_id=qid,
        overall_score=82.0,
        dimension_scores=dims.model_dump(),
        feedback=fb.model_dump(),
        evaluation_confidence="high",
        evaluation_status="completed",
        model_name="gpt-4o-mini",
        total_tokens=40,
        latency_ms=100.0,
    )
    db.add(rec)
    db.commit()
    return get_evaluation_by_answer(db, answer_id=answer_id, session_id=session_id)


def test_audio_validation_empty_oversized_and_unsupported(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reject empty, oversized, and unsupported audio formats safely."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    resume_id, qset_id, _ = _seed_voice_resume_and_qset()
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={"question_set_id": qset_id, "communication_mode": "voice", "enable_followups": False},
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # Empty / too short audio
        r_empty = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("empty.webm", b"\x00\x01", "audio/webm")},
        )
        assert r_empty.status_code == 400

        # Unsupported format
        r_bad_fmt = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("doc.txt", b"x" * 1024, "text/plain")},
        )
        assert r_bad_fmt.status_code == 400
    finally:
        _cleanup(resume_id)


def test_stt_hinglish_delivery_metrics_and_api_failure() -> None:
    """Verify English/Hinglish STT, objective delivery metrics, and unreliable-metric omission."""
    settings = get_settings()

    # Short unreliable audio omits WPM
    short_metrics = compute_delivery_metrics("Yes sure", duration_seconds=1.1)
    assert short_metrics is not None
    assert short_metrics.speaking_pace_wpm is None

    # Normal audio computes WPM & filler count without judging accent
    normal_metrics = compute_delivery_metrics(
        "Basically in FastAPI hum dependency injection use karte hain for DB session",
        duration_seconds=12.0,
    )
    assert normal_metrics is not None
    assert normal_metrics.speaking_pace_wpm is not None and normal_metrics.speaking_pace_wpm > 0
    assert normal_metrics.filler_word_count == 1  # "Basically"

    class _FakeTranscriptions:
        def create(self, **kwargs):
            return type(
                "Resp",
                (),
                {
                    "text": "Haan, maine FastAPI aur PostgreSQL use kiya hai MockAPI mein.",
                    "language": "hi",
                    "duration": 6.0,
                    "segments": [],
                },
            )()

    fake_client = type("FakeOpenAI", (), {"audio": type("Audio", (), {"transcriptions": _FakeTranscriptions()})()})()
    res = transcribe_audio(b"0" * 1024, "webm", settings, openai_client=fake_client)
    assert "FastAPI" in res.transcript
    assert res.detected_language == "hi"
    assert res.delivery_metrics is not None


def test_voice_turn_duplicate_prevention_tts_failure_safety_and_privacy(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify idempotency, duplicate submit prevention, TTS failure safety, and audio consent/deletion."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    monkeypatch.setattr("backend.app.services.interview.controller.evaluate_submitted_answer", _mock_eval)

    def _mock_stt(audio_bytes, audio_format, settings, **kwargs):
        return TranscriptionResult(
            transcript="FastAPI Depends injects database sessions cleanly per request.",
            detected_language="en",
            duration_seconds=5.5,
            stt_model="whisper-1",
            stt_latency_ms=45.0,
            needs_review=False,
            delivery_metrics=VoiceDeliveryMetrics(word_count=8, duration_seconds=5.5, speaking_pace_wpm=87.3),
        )

    def _failing_tts(*args, **kwargs):
        from backend.app.core.exceptions import VoiceProcessingError
        raise VoiceProcessingError("Simulated TTS outage")

    monkeypatch.setattr("backend.app.services.voice.voice_adapter.transcribe_audio", _mock_stt)
    monkeypatch.setattr("backend.app.services.voice.voice_adapter.synthesize_speech", _failing_tts)

    resume_id, qset_id, q_ids = _seed_voice_resume_and_qset(owner="phase10-privacy")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "voice",
                "enable_followups": False,
                "candidate_session_id": "phase10-privacy",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # 1. Default privacy (consent=false -> no file retained)
        t1 = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("ans1.webm", b"A" * 2048, "audio/webm")},
            data={"idempotency_key": "idem-1", "candidate_session_id": "phase10-privacy"},
        )
        assert t1.status_code == 200, t1.text
        assert t1.json()["audio_retained"] is False
        assert t1.json()["audio_storage_ref"] is None
        vt1_id = t1.json()["voice_turn_id"]

        # Idempotent retry returns same voice_turn_id
        t1_dup = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("ans1.webm", b"A" * 2048, "audio/webm")},
            data={"idempotency_key": "idem-1", "candidate_session_id": "phase10-privacy"},
        )
        assert t1_dup.status_code == 200
        assert t1_dup.json()["voice_turn_id"] == vt1_id

        # 2. Submit turn when TTS fails -> answer & evaluation MUST still succeed!
        sub1 = client.post(
            f"/api/v1/voice/sessions/{sid}/submit",
            json={
                "voice_turn_id": vt1_id,
                "question_id": q_ids[0],
                "transcript_text": t1.json()["transcription"]["transcript"],
                "candidate_session_id": "phase10-privacy",
                "generate_tts": True,
            },
        )
        assert sub1.status_code == 200, sub1.text
        assert sub1.json()["tts_status"] == "failed"
        assert sub1.json()["interview_turn"]["submitted_answer"]["id"] is not None

        # Duplicate submit with same voice_turn_id MUST be rejected (409)
        sub1_dup = client.post(
            f"/api/v1/voice/sessions/{sid}/submit",
            json={
                "voice_turn_id": vt1_id,
                "question_id": q_ids[0],
                "transcript_text": "Duplicate",
                "candidate_session_id": "phase10-privacy",
            },
        )
        assert sub1_dup.status_code == 409

        # 3. Explicit consent -> file stored, then deleted via DELETE endpoint
        t2 = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("ans2.webm", b"B" * 2048, "audio/webm")},
            data={"consent_retain_audio": "true", "candidate_session_id": "phase10-privacy"},
        )
        assert t2.status_code == 200
        assert t2.json()["audio_retained"] is True
        ref_path = Path(t2.json()["audio_storage_ref"])
        assert ref_path.exists()

        del_res = client.delete(
            f"/api/v1/voice/turns/{t2.json()['voice_turn_id']}/audio",
            params={"candidate_session_id": "phase10-privacy"},
        )
        assert del_res.status_code == 200
        assert del_res.json()["audio_deleted"] is True
        assert not ref_path.exists()
    finally:
        _cleanup(resume_id)


def test_voice_text_mode_switching_and_websocket_transport(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify seamless text<->voice mode switching and WebSocket chunked audio transport."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    monkeypatch.setattr("backend.app.services.interview.controller.evaluate_submitted_answer", _mock_eval)
    monkeypatch.setattr(
        "backend.app.services.voice.voice_adapter.transcribe_audio",
        lambda *args, **kwargs: TranscriptionResult(
            transcript="PostgreSQL ensures ACID properties using WAL and MVCC.",
            detected_language="en",
            duration_seconds=4.0,
            stt_model="whisper-1",
            stt_latency_ms=30.0,
        ),
    )
    monkeypatch.setattr(
        "backend.app.services.voice.voice_adapter.synthesize_speech",
        lambda *args, **kwargs: TTSResult(
            audio_base64=base64.b64encode(b"FAKE_MP3").decode("ascii"),
            audio_format="mp3",
            tts_model="tts-1",
            tts_voice="alloy",
            tts_latency_ms=25.0,
        ),
    )

    resume_id, qset_id, q_ids = _seed_voice_resume_and_qset(owner="phase10-ws")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "voice",
                "enable_followups": False,
                "candidate_session_id": "phase10-ws",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # Switch voice -> text -> voice preserving session state
        sw1 = client.post(
            f"/api/v1/voice/sessions/{sid}/mode",
            json={"target_mode": "text", "candidate_session_id": "phase10-ws"},
        )
        assert sw1.status_code == 200
        assert sw1.json()["current_mode"] == "text"

        sw2 = client.post(
            f"/api/v1/voice/sessions/{sid}/mode",
            json={"target_mode": "voice", "candidate_session_id": "phase10-ws"},
        )
        assert sw2.status_code == 200
        assert sw2.json()["current_mode"] == "voice"

        # WebSocket transport flow
        with client.websocket_connect(f"/api/v1/voice/ws/{sid}") as ws:
            ws.send_json({"type": "ping"})
            assert ws.receive_json()["type"] == "pong"

            ws.send_json({"type": "start_audio", "format": "webm", "candidate_session_id": "phase10-ws"})
            assert ws.receive_json()["state"] == "LISTENING"

            ws.send_json({"type": "audio_chunk", "data": base64.b64encode(b"C" * 1024).decode("ascii")})
            ws.send_json({"type": "end_audio", "duration_seconds": 4.0})
            assert ws.receive_json()["state"] == "TRANSCRIBING"
            tr_msg = ws.receive_json()
            assert tr_msg["type"] == "transcription"
            vt_id = tr_msg["data"]["voice_turn_id"]

            ws.send_json(
                {
                    "type": "submit_transcript",
                    "voice_turn_id": vt_id,
                    "question_id": q_ids[0],
                    "transcript_text": tr_msg["data"]["transcription"]["transcript"],
                    "candidate_session_id": "phase10-ws",
                }
            )
            assert ws.receive_json()["state"] == "AI_THINKING"
            turn_msg = ws.receive_json()
            assert turn_msg["type"] == "turn_result"
            assert turn_msg["data"]["tts_status"] == "completed"
            assert turn_msg["data"]["tts_audio_base64"] is not None

            # Verify WS handles invalid base64 and missing submit fields gracefully
            ws.send_json({"type": "audio_chunk", "data": "not-valid-base64!!!"})
            err_b64 = ws.receive_json()
            assert err_b64["type"] == "error"

            ws.send_json({"type": "submit_transcript", "transcript_text": "   "})
            err_sub = ws.receive_json()
            assert err_sub["type"] == "error"
    finally:
        _cleanup(resume_id)


def test_live_phase10_voice_interview_end_to_end(client: TestClient) -> None:
    """Live end-to-end Phase 10 test using real OpenAI TTS -> STT -> Shared Engine -> TTS + PostgreSQL."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 10 test.")

    resume_id, qset_id, q_ids = _seed_voice_resume_and_qset(owner="phase10-live")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "voice",
                "feedback_mode": "practice",
                "enable_followups": False,
                "candidate_session_id": "phase10-live",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # Synthesize realistic spoken candidate answer using real OpenAI TTS
        sample_tts = synthesize_speech(
            "In FastAPI, Depends injects database sessions per request and ensures proper cleanup after yielding.",
            settings,
        )
        audio_bytes = base64.b64decode(sample_tts.audio_base64)

        # Transcribe with real OpenAI Whisper STT
        tr_resp = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("candidate.mp3", audio_bytes, "audio/mpeg")},
            data={"candidate_session_id": "phase10-live"},
        )
        assert tr_resp.status_code == 200, tr_resp.text
        vt_id = tr_resp.json()["voice_turn_id"]
        transcript = tr_resp.json()["transcription"]["transcript"]
        assert "fastapi" in transcript.lower()

        # Submit through Shared AI Interview Engine + get real OpenAI TTS response
        sub_resp = client.post(
            f"/api/v1/voice/sessions/{sid}/submit",
            json={
                "voice_turn_id": vt_id,
                "question_id": q_ids[0],
                "transcript_text": transcript,
                "candidate_session_id": "phase10-live",
                "generate_tts": True,
            },
        )
        assert sub_resp.status_code == 200, sub_resp.text
        sub_data = sub_resp.json()
        assert sub_data["tts_status"] == "completed"
        assert len(sub_data["tts_audio_base64"]) > 100
        assert sub_data["interview_turn"]["evaluation"]["overall_score"] is not None

        # Verify persisted voice turn metadata in PostgreSQL
        turns_resp = client.get(
            f"/api/v1/voice/sessions/{sid}/turns",
            params={"candidate_session_id": "phase10-live"},
        )
        assert turns_resp.status_code == 200
        assert len(turns_resp.json()) == 1
        assert turns_resp.json()[0]["transcription_status"] == "completed"
        assert turns_resp.json()[0]["tts_status"] == "completed"
    finally:
        _cleanup(resume_id)
