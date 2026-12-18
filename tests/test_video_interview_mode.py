"""Tests for Phase 11: Real-Time Video Interview Mode & WebRTC Signaling."""

import base64
import uuid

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
from backend.app.schemas.voice import TTSResult, TranscriptionResult

SAMPLE_SDP_OFFER = (
    "v=0\r\n"
    "o=- 12345 2 IN IP4 127.0.0.1\r\n"
    "s=-\r\n"
    "t=0 0\r\n"
    "a=group:BUNDLE 0 1\r\n"
    "m=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"
    "a=mid:0\r\n"
    "a=fingerprint:sha-256 AA:BB:CC:DD\r\n"
    "a=rtpmap:111 opus/48000/2\r\n"
    "m=video 9 UDP/TLS/RTP/SAVPF 96\r\n"
    "a=mid:1\r\n"
    "a=fingerprint:sha-256 AA:BB:CC:DD\r\n"
    "a=rtpmap:96 VP8/90000\r\n"
)


def _seed_video_resume_and_qset(owner: str = "phase11-owner") -> tuple[str, str, list[str]]:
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
                description="Built a FastAPI + PostgreSQL REST service.",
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
                original_filename="phase11.pdf",
                file_path="storage/resumes/phase11.pdf",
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
                target_role="Backend Intern",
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
                    question_text=f"Question {idx}: Explain how FastAPI handles async dependencies and DB transactions.",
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
                        "follow_up_suggestions": ["Ask about connection pooling."],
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
            acknowledgement="Thank you.",
            interviewer_message="Got it. Let's continue to the next question.",
        ),
        35,
        85.0,
    )


def _mock_eval(db, *, session_id: str, answer_id: str, **kwargs) -> AnswerEvaluationResponse:
    from backend.app.models.evaluation import AnswerEvaluationRecord
    from backend.app.models.interview import InterviewAnswerRecord
    from backend.app.services.evaluation.service import get_evaluation_by_answer

    ans = db.get(InterviewAnswerRecord, answer_id)
    qid = ans.question_id if ans else str(uuid.uuid4())
    dims = DimensionScores(
        technical_accuracy=85.0,
        conceptual_understanding=84.0,
        problem_solving_and_reasoning=82.0,
        completeness=80.0,
        communication_clarity=86.0,
    )
    fb = EvaluationFeedback(
        summary="Strong answer.",
        strengths=["Accurate explanation."],
        incorrect_statements=[],
        missing_concepts=[],
        improvement_suggestions=[],
        expected_answer_points=["Depends()"],
        ideal_answer="Depends resolves per-request dependencies cleanly.",
        evidence_and_reasoning="Covered core mechanism.",
    )
    rec = AnswerEvaluationRecord(
        id=str(uuid.uuid4()),
        session_id=session_id,
        answer_id=answer_id,
        question_id=qid,
        overall_score=83.5,
        dimension_scores=dims.model_dump(),
        feedback=fb.model_dump(),
        evaluation_confidence="high",
        evaluation_status="completed",
        model_name="gpt-4o-mini",
        total_tokens=40,
        latency_ms=95.0,
    )
    db.add(rec)
    db.commit()
    return get_evaluation_by_answer(db, answer_id=answer_id, session_id=session_id)


def test_webrtc_config_offer_answer_ice_and_media_state_persistence(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify STUN/TURN config, SDP offer/answer, ICE exchange, media toggles, and session isolation."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    resume_id, qset_id, _ = _seed_video_resume_and_qset(owner="phase11-rtc")
    try:
        cfg = client.get("/api/v1/video/config")
        assert cfg.status_code == 200
        assert len(cfg.json()["ice_servers"]) >= 1

        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "video",
                "enable_followups": False,
                "candidate_session_id": "phase11-rtc",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # Invalid SDP offer rejected
        bad_offer = client.post(
            f"/api/v1/video/sessions/{sid}/offer",
            json={"sdp": "not-an-sdp-offer", "candidate_session_id": "phase11-rtc"},
        )
        assert bad_offer.status_code == 400

        # Valid SDP offer -> SDP answer
        offer_res = client.post(
            f"/api/v1/video/sessions/{sid}/offer",
            json={
                "sdp": SAMPLE_SDP_OFFER,
                "camera_available": True,
                "camera_enabled": True,
                "mic_available": True,
                "mic_muted": False,
                "candidate_session_id": "phase11-rtc",
            },
        )
        assert offer_res.status_code == 200, offer_res.text
        conn_id = offer_res.json()["connection_id"]
        assert "m=audio" in offer_res.json()["sdp"]
        assert "m=video" in offer_res.json()["sdp"]

        # ICE candidate exchange
        ice_res = client.post(
            f"/api/v1/video/sessions/{sid}/ice-candidate",
            json={
                "connection_id": conn_id,
                "candidate": "candidate:1 1 UDP 2122252543 192.168.1.2 54321 typ host",
                "sdp_mid": "0",
                "sdp_mline_index": 0,
                "candidate_session_id": "phase11-rtc",
            },
        )
        assert ice_res.status_code == 200
        assert ice_res.json()["ice_candidate_count"] == 1

        # Update connected + camera off + mic muted + reconnect attempt
        st_res = client.post(
            f"/api/v1/video/sessions/{sid}/state",
            json={
                "connection_id": conn_id,
                "webrtc_state": "connected",
                "ice_connection_state": "connected",
                "camera_enabled": False,
                "mic_muted": True,
                "reconnect_attempt": True,
                "connection_latency_ms": 42.5,
                "candidate_session_id": "phase11-rtc",
            },
        )
        assert st_res.status_code == 200
        body = st_res.json()
        assert body["webrtc_state"] == "connected"
        assert body["camera_enabled"] is False
        assert body["mic_muted"] is True
        assert body["reconnect_attempts"] == 1

        # Ownership isolation (403)
        assert (
            client.get(
                f"/api/v1/video/sessions/{sid}/state",
                params={"candidate_session_id": "wrong-owner"},
            ).status_code
            == 403
        )
    finally:
        _cleanup(resume_id)


def test_video_websocket_signaling_and_mode_switching(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify WebSocket WebRTC signaling and switching between video, voice, and text modes."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    monkeypatch.setattr("backend.app.services.interview.controller.evaluate_submitted_answer", _mock_eval)
    monkeypatch.setattr(
        "backend.app.services.voice.voice_adapter.transcribe_audio",
        lambda *args, **kwargs: TranscriptionResult(
            transcript="FastAPI dependency injection manages DB sessions cleanly.",
            detected_language="en",
            duration_seconds=4.5,
            stt_model="whisper-1",
            stt_latency_ms=32.0,
        ),
    )
    monkeypatch.setattr(
        "backend.app.services.voice.voice_adapter.synthesize_speech",
        lambda *args, **kwargs: TTSResult(
            audio_base64=base64.b64encode(b"VIDEO_TTS").decode("ascii"),
            audio_format="mp3",
            tts_model="tts-1",
            tts_voice="alloy",
            tts_latency_ms=28.0,
        ),
    )

    resume_id, qset_id, q_ids = _seed_video_resume_and_qset(owner="phase11-ws")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "video",
                "feedback_mode": "practice",
                "enable_followups": False,
                "candidate_session_id": "phase11-ws",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        with client.websocket_connect(f"/api/v1/video/ws/{sid}") as ws:
            ws.send_json({"type": "get_config"})
            cfg_msg = ws.receive_json()
            assert cfg_msg["type"] == "config"

            ws.send_json({"type": "offer", "sdp": SAMPLE_SDP_OFFER, "candidate_session_id": "phase11-ws"})
            ans_msg = ws.receive_json()
            assert ans_msg["type"] == "answer"
            conn_id = ans_msg["data"]["connection_id"]

            ws.send_json(
                {
                    "type": "ice_candidate",
                    "connection_id": conn_id,
                    "candidate": "candidate:1 1 UDP 2122252543 127.0.0.1 50000 typ host",
                    "candidate_session_id": "phase11-ws",
                }
            )
            assert ws.receive_json()["type"] == "ice_ack"

            ws.send_json(
                {
                    "type": "media_state",
                    "connection_id": conn_id,
                    "webrtc_state": "connected",
                    "candidate_session_id": "phase11-ws",
                }
            )
            assert ws.receive_json()["data"]["webrtc_state"] == "connected"

        # Submit audio answer reusing Phase 10 voice pipeline
        sub = client.post(
            f"/api/v1/voice/sessions/{sid}/submit",
            json={
                "question_id": q_ids[0],
                "transcript_text": "FastAPI Depends handles DB session setup and teardown.",
                "candidate_session_id": "phase11-ws",
                "generate_tts": True,
            },
        )
        assert sub.status_code == 200
        assert sub.json()["interview_turn"]["evaluation"]["overall_score"] == 83.5

        # Safe mode switching video -> voice -> text -> video without losing state
        for target in ["voice", "text", "video"]:
            sw = client.post(
                f"/api/v1/video/sessions/{sid}/mode",
                json={"target_mode": target, "candidate_session_id": "phase11-ws"},
            )
            assert sw.status_code == 200
            assert sw.json()["current_mode"] == target

        # Progress still reflects 1 answered question
        prog = client.get(f"/api/v1/interviews/sessions/{sid}/progress").json()
        assert prog["answered_questions"] == 1
    finally:
        _cleanup(resume_id)


def test_live_phase11_video_interview_end_to_end(client: TestClient) -> None:
    """Live Phase 11 end-to-end test: WebRTC signaling + real OpenAI STT/TTS + Shared Engine + PostgreSQL."""
    settings = get_settings()
    if not settings.is_openai_configured:
        pytest.skip("OPENAI_API_KEY not configured for live Phase 11 test.")

    from backend.app.services.voice.tts_service import synthesize_speech

    resume_id, qset_id, q_ids = _seed_video_resume_and_qset(owner="phase11-live")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={
                "question_set_id": qset_id,
                "communication_mode": "video",
                "feedback_mode": "practice",
                "enable_followups": False,
                "candidate_session_id": "phase11-live",
            },
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # WebRTC signaling handshake
        offer_res = client.post(
            f"/api/v1/video/sessions/{sid}/offer",
            json={"sdp": SAMPLE_SDP_OFFER, "candidate_session_id": "phase11-live"},
        )
        assert offer_res.status_code == 200
        conn_id = offer_res.json()["connection_id"]
        assert (
            client.post(
                f"/api/v1/video/sessions/{sid}/state",
                json={"connection_id": conn_id, "webrtc_state": "connected", "candidate_session_id": "phase11-live"},
            ).status_code
            == 200
        )

        # Real OpenAI TTS -> STT -> Shared Engine -> TTS
        tts = synthesize_speech(
            "In FastAPI, async dependencies with yield manage PostgreSQL session commits and rollbacks cleanly.",
            settings,
        )
        tr = client.post(
            f"/api/v1/voice/sessions/{sid}/transcribe",
            files={"audio": ("video_ans.mp3", base64.b64decode(tts.audio_base64), "audio/mpeg")},
            data={"candidate_session_id": "phase11-live"},
        )
        assert tr.status_code == 200, tr.text
        sub = client.post(
            f"/api/v1/voice/sessions/{sid}/submit",
            json={
                "voice_turn_id": tr.json()["voice_turn_id"],
                "question_id": q_ids[0],
                "transcript_text": tr.json()["transcription"]["transcript"],
                "candidate_session_id": "phase11-live",
                "generate_tts": True,
            },
        )
        assert sub.status_code == 200, sub.text
        assert sub.json()["tts_status"] == "completed"
        assert sub.json()["interview_turn"]["evaluation"]["overall_score"] is not None
    finally:
        _cleanup(resume_id)
