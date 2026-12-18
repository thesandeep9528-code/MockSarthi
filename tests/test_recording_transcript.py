"""Tests for Phase 13: Interview Recording & Transcript Management."""

from pathlib import Path
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from backend.app.core.config import get_settings
from backend.app.core.exceptions import RecordingStorageError
from backend.app.database.init_db import init_db
from backend.app.database.session import get_session_factory
from backend.app.models.question import GeneratedQuestionRecord, QuestionSetRecord
from backend.app.models.resume import ResumeRecord
from backend.app.schemas.interview import LLMInterviewerTurnOutput
from backend.app.schemas.resume import (
    CandidateProfile,
    EducationItem,
    ProjectItem,
    SkillsProfile,
)


def _seed_recording_session(owner: str = "phase13-owner") -> tuple[str, str, list[str]]:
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
                original_filename="phase13.pdf",
                file_path="storage/resumes/phase13.pdf",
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
                    question_text=f"Question {idx}: Explain FastAPI Depends and PostgreSQL transactions.",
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
            acknowledgement="Understood.",
            interviewer_message="Thank you. Let's move to the next question.",
        ),
        30,
        75.0,
    )


def test_recording_consent_lifecycle_auto_stop_playback_and_deletion(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify consent gate, pause/resume/auto-stop, upload, signed playback, unauthorized 403, and confirmed deletion."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    resume_id, qset_id, _ = _seed_recording_session(owner="phase13-rec")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={"question_set_id": qset_id, "communication_mode": "video", "enable_followups": False, "candidate_session_id": "phase13-rec"},
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        # 1. Recording without consent must fail (400)
        no_consent = client.post(
            f"/api/v1/recordings/sessions/{sid}/start",
            json={"recording_type": "audio", "consent_granted": False, "candidate_session_id": "phase13-rec"},
        )
        assert no_consent.status_code == 400

        # 2. Start consented audio recording
        rec = client.post(
            f"/api/v1/recordings/sessions/{sid}/start",
            json={"recording_type": "audio", "consent_granted": True, "candidate_session_id": "phase13-rec"},
        )
        assert rec.status_code == 200, rec.text
        rec_id = rec.json()["id"]
        assert rec.json()["recording_state"] == "RECORDING"

        # Duplicate active recording prevented (409)
        dup_start = client.post(
            f"/api/v1/recordings/sessions/{sid}/start",
            json={"recording_type": "video_audio", "consent_granted": True, "candidate_session_id": "phase13-rec"},
        )
        assert dup_start.status_code == 409

        # Pause and resume
        p_res = client.post(
            f"/api/v1/recordings/{rec_id}/state",
            json={"target_state": "PAUSED", "duration_seconds": 3.5, "candidate_session_id": "phase13-rec"},
        )
        assert p_res.status_code == 200
        assert p_res.json()["recording_state"] == "PAUSED"

        r_res = client.post(
            f"/api/v1/recordings/{rec_id}/state",
            json={"target_state": "RECORDING", "candidate_session_id": "phase13-rec"},
        )
        assert r_res.status_code == 200
        assert r_res.json()["recording_state"] == "RECORDING"

        # Ending the interview automatically transitions active recording to STOPPING
        end_res = client.post(f"/api/v1/interviews/sessions/{sid}/end", json={"cancel": False})
        assert end_res.status_code == 200
        recs_after_end = client.get(
            f"/api/v1/recordings/sessions/{sid}",
            params={"candidate_session_id": "phase13-rec"},
        ).json()
        assert recs_after_end[0]["recording_state"] == "STOPPING"

        # Upload media
        up_res = client.post(
            f"/api/v1/recordings/{rec_id}/upload",
            files={"media": ("interview.webm", b"WEBM_MEDIA_BYTES_" * 40, "audio/webm")},
            data={"duration_seconds": "12.5", "candidate_session_id": "phase13-rec"},
        )
        assert up_res.status_code == 200, up_res.text
        assert up_res.json()["recording_state"] == "SAVED"
        assert up_res.json()["file_size_bytes"] > 256

        # Unauthorized user cannot access recording or playback URL
        assert (
            client.post(
                f"/api/v1/recordings/{rec_id}/playback-url",
                params={"candidate_session_id": "intruder"},
            ).status_code
            == 403
        )

        # Authorized signed playback URL & stream
        pb_res = client.post(
            f"/api/v1/recordings/{rec_id}/playback-url",
            params={"candidate_session_id": "phase13-rec"},
        )
        assert pb_res.status_code == 200
        pb_url = pb_res.json()["playback_url"]
        stream_res = client.get(pb_url)
        assert stream_res.status_code == 200
        assert stream_res.content.startswith(b"WEBM_MEDIA_BYTES_")

        # Expired / tampered token rejected (403)
        bad_stream = client.get(f"/api/v1/recordings/{rec_id}/stream?token=0000000000000000&expires={int(time.time()) + 60}")
        assert bad_stream.status_code == 403

        # Deletion without confirm=true rejected (400)
        assert (
            client.delete(
                f"/api/v1/recordings/{rec_id}",
                params={"confirm": "false", "candidate_session_id": "phase13-rec"},
            ).status_code
            == 400
        )

        # Confirmed deletion removes both file and DB row
        del_res = client.delete(
            f"/api/v1/recordings/{rec_id}",
            params={"confirm": "true", "candidate_session_id": "phase13-rec"},
        )
        assert del_res.status_code == 200
        assert del_res.json()["deleted"] is True
        assert client.get(f"/api/v1/recordings/sessions/{sid}", params={"candidate_session_id": "phase13-rec"}).json() == []
    finally:
        _cleanup(resume_id)


def test_recording_storage_deletion_failure_does_not_claim_deleted(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If underlying storage deletion fails, DB metadata is preserved and error is returned."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    resume_id, qset_id, _ = _seed_recording_session(owner="phase13-delfail")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={"question_set_id": qset_id, "communication_mode": "audio" if False else "voice", "enable_followups": False, "candidate_session_id": "phase13-delfail"},
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200

        rec_id = client.post(
            f"/api/v1/recordings/sessions/{sid}/start",
            json={"recording_type": "video_audio", "consent_granted": True, "candidate_session_id": "phase13-delfail"},
        ).json()["id"]

        up = client.post(
            f"/api/v1/recordings/{rec_id}/upload",
            files={"media": ("video.webm", b"VIDEO_BYTES_" * 40, "video/webm")},
            data={"duration_seconds": "5.0", "candidate_session_id": "phase13-delfail"},
        )
        assert up.status_code == 200

        def _fail_del(*args, **kwargs):
            raise RecordingStorageError("Simulated disk/S3 outage")

        monkeypatch.setattr("backend.app.services.recording.recording_service.delete_recording_object", _fail_del)
        del_fail = client.delete(
            f"/api/v1/recordings/{rec_id}",
            params={"confirm": "true", "candidate_session_id": "phase13-delfail"},
        )
        assert del_fail.status_code == 502

        # DB record must still exist
        recs = client.get(f"/api/v1/recordings/sessions/{sid}", params={"candidate_session_id": "phase13-delfail"}).json()
        assert len(recs) == 1

        # Cleanup actual file via real function
        monkeypatch.undo()
        assert (
            client.delete(
                f"/api/v1/recordings/{rec_id}",
                params={"confirm": "true", "candidate_session_id": "phase13-delfail"},
            ).status_code
            == 200
        )
    finally:
        _cleanup(resume_id)


def test_transcript_consent_reuse_correction_and_deletion(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify separate transcript consent, Phase 5 message reuse, correction preserving original, and transcript-only deletion."""
    monkeypatch.setattr("backend.app.services.interview.controller.generate_interviewer_turn", _mock_turn)
    monkeypatch.setattr("backend.app.services.interview.controller.evaluate_submitted_answer", lambda *a, **kw: None)

    resume_id, qset_id, q_ids = _seed_recording_session(owner="phase13-tr")
    try:
        sess = client.post(
            "/api/v1/interviews/sessions",
            json={"question_set_id": qset_id, "communication_mode": "text", "enable_followups": False, "candidate_session_id": "phase13-tr"},
        ).json()
        sid = sess["id"]
        assert client.post(f"/api/v1/interviews/sessions/{sid}/start").status_code == 200
        assert (
            client.post(
                f"/api/v1/interviews/sessions/{sid}/answer",
                json={"question_id": q_ids[0], "answer_text": "FastAPI Depends manages DB sessions cleanly.", "input_source": "text"},
            ).status_code
            == 200
        )

        # Generating transcript without consent is rejected (400)
        assert (
            client.post(
                f"/api/v1/recordings/sessions/{sid}/transcript/generate",
                params={"candidate_session_id": "phase13-tr"},
            ).status_code
            == 400
        )

        # Grant transcript consent separately (even without media recording!)
        c_res = client.post(
            f"/api/v1/recordings/sessions/{sid}/transcript/consent",
            json={"consent_granted": True, "candidate_session_id": "phase13-tr"},
        )
        assert c_res.status_code == 200
        assert c_res.json()["consent_granted"] is True

        # Generate transcript reusing Phase 5 conversation messages
        g_res = client.post(
            f"/api/v1/recordings/sessions/{sid}/transcript/generate",
            params={"candidate_session_id": "phase13-tr"},
        )
        assert g_res.status_code == 200, g_res.text
        tr = g_res.json()
        assert tr["status"] == "ready"
        assert len(tr["segments_original"]) == 3
        assert tr["segments_original"][0]["speaker"] == "AI Interviewer"
        assert tr["segments_original"][1]["speaker"] == "Candidate"

        # Correct candidate segment while retaining original
        corrected = list(tr["segments_original"])
        corrected[1] = dict(corrected[1], text="FastAPI Depends() manages PostgreSQL sessions cleanly.")
        p_res = client.patch(
            f"/api/v1/recordings/sessions/{sid}/transcript",
            json={"segments": corrected, "candidate_session_id": "phase13-tr"},
        )
        assert p_res.status_code == 200
        assert p_res.json()["segments_original"][1]["text"] == "FastAPI Depends manages DB sessions cleanly."
        assert p_res.json()["segments_corrected"][1]["text"] == "FastAPI Depends() manages PostgreSQL sessions cleanly."

        # Archive summary reflects transcript availability
        sum_res = client.get(
            f"/api/v1/recordings/sessions/{sid}/summary",
            params={"candidate_session_id": "phase13-tr"},
        )
        assert sum_res.status_code == 200
        assert sum_res.json()["transcript_available"] is True
        assert sum_res.json()["recording_available"] is False

        # Delete transcript only; interview session & history remain intact
        del_tr = client.delete(
            f"/api/v1/recordings/sessions/{sid}/transcript",
            params={"confirm": "true", "candidate_session_id": "phase13-tr"},
        )
        assert del_tr.status_code == 200
        assert del_tr.json()["transcript_deleted"] is True
        assert len(client.get(f"/api/v1/interviews/sessions/{sid}/history").json()) == 3
    finally:
        _cleanup(resume_id)


def test_recording_browser_widgets_render_and_pass_js_syntax(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify Phase 13 browser recording and playback widgets render valid HTML/JS."""
    import re
    import shutil
    import subprocess
    import streamlit.components.v1 as components
    from frontend.components.recording_component import (
        render_media_player_with_transcript_seek,
        render_recording_controls_widget,
    )

    rendered: list[str] = []
    monkeypatch.setattr(components, "html", lambda html, height=None: rendered.append(html))

    render_recording_controls_widget(
        backend_url="http://127.0.0.1:8000",
        session_id="sess-rec-1",
        candidate_session_id="cand-1",
        recording_type="audio",
        consent_granted=False,
        interview_status="IN_PROGRESS",
    )
    render_media_player_with_transcript_seek(
        playback_url="http://127.0.0.1:8000/api/v1/recordings/r1/stream?token=abc&expires=999",
        recording_type="video_audio",
        segments=[{"speaker": "Candidate", "text": "Hello", "timestamp_seconds": 1.5}],
    )
    assert len(rendered) == 2
    assert "Explicit consent is required" in rendered[0]
    assert "ms-hist-player" in rendered[1]

    node_bin = shutil.which("node")
    if node_bin:
        for html in rendered:
            m = re.search(r"<script>(.*?)</script>", html, flags=re.DOTALL)
            assert m is not None
            proc = subprocess.run(
                [node_bin, "--check"],
                input=m.group(1),
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            assert proc.returncode == 0, proc.stderr

        # Execute transcript-seek player JS in Node DOM harness
        seek_script = re.search(r"<script>(.*?)</script>", rendered[1], flags=re.DOTALL).group(1)
        seek_harness = """
        const rows = [];
        const player = { currentTime: 0, play() { return Promise.resolve(); } };
        const listEl = { innerHTML: "", appendChild(r) { rows.push(r); } };
        global.document = {
          getElementById(id) { return id === "ms-hist-player" ? player : listEl; },
          createElement() { return { style: {}, innerHTML: "", onclick: null }; },
        };
        """ + seek_script + """
        if (rows.length !== 1 || !rows[0].onclick) throw new Error("Missing seek row");
        rows[0].onclick();
        if (player.currentTime !== 1.5) throw new Error("Seek did not update currentTime");
        console.log("NODE_RECORDING_SEEK_OK");
        """
        proc2 = subprocess.run(
            [node_bin, "-e", seek_harness],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        assert proc2.returncode == 0, proc2.stderr
        assert "NODE_RECORDING_SEEK_OK" in proc2.stdout


def test_s3_private_storage_adapter_save_presign_and_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify S3 storage branch handles missing credentials, upload, presigned URLs, and deletion."""
    from backend.app.core.config import Settings
    from backend.app.core.exceptions import ConfigurationError
    from backend.app.services.recording.storage_adapter import (
        delete_recording_object,
        generate_s3_presigned_url,
        save_recording_object,
    )

    bad_settings = Settings(recording_storage_provider="s3")
    with pytest.raises(ConfigurationError):
        save_recording_object(b"WEBM" * 100, "sess-1", "webm", bad_settings)

    calls: list[tuple[str, dict]] = []

    class _FakeS3Client:
        def put_object(self, **kwargs):
            calls.append(("put_object", kwargs))

        def generate_presigned_url(self, op, Params, ExpiresIn):
            calls.append(("presign", {"op": op, "Params": Params, "ExpiresIn": ExpiresIn}))
            return f"https://s3.example.com/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}"

        def delete_object(self, **kwargs):
            calls.append(("delete_object", kwargs))

    monkeypatch.setattr(
        "backend.app.services.recording.storage_adapter._build_s3_client",
        lambda settings: _FakeS3Client(),
    )
    s3_settings = Settings(
        recording_storage_provider="s3",
        recording_s3_bucket="mocksarthi-private",
        recording_signed_url_ttl_seconds=180,
    )
    provider, key = save_recording_object(b"WEBM" * 100, "sess-s3", "webm", s3_settings)
    assert provider == "s3"
    assert key.startswith("sess-s3/")

    url, _ = generate_s3_presigned_url(key, s3_settings)
    assert "mocksarthi-private" in url and "X-Amz-Expires=180" in url

    assert delete_recording_object("s3", key, s3_settings) is True
    assert [c[0] for c in calls] == ["put_object", "presign", "delete_object"]
