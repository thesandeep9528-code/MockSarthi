"""Browser MediaRecorder Manager & Playback Component (Phase 13)."""

import json
import streamlit.components.v1 as components


def render_recording_controls_widget(
    *,
    backend_url: str,
    session_id: str,
    candidate_session_id: str,
    recording_type: str,
    consent_granted: bool,
    interview_status: str,
) -> None:
    """Render browser-side recording controls with explicit consent, REC indicator, timer, and upload."""
    cfg_json = json.dumps(
        {
            "httpBase": backend_url.rstrip("/"),
            "sessionId": session_id,
            "candidateSessionId": candidate_session_id,
            "recordingType": recording_type,
            "consentGranted": consent_granted,
            "interviewStatus": interview_status,
        }
    )

    html = f"""
    <div style="font-family:system-ui,-apple-system,sans-serif; border:1px solid #cbd5e1; border-radius:10px; padding:12px; background:#f8fafc;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
        <div style="display:flex; align-items:center; gap:8px;">
          <span id="rec-dot" style="display:inline-block; width:10px; height:10px; border-radius:50%; background:#94a3b8;"></span>
          <strong style="font-size:13px;">Session Recording ({recording_type})</strong>
          <span id="rec-state" style="padding:2px 8px; border-radius:10px; font-size:11px; background:#e2e8f0; color:#1e293b;">NOT_STARTED</span>
        </div>
        <div id="rec-timer" style="font-family:monospace; font-size:13px; color:#334155;">00:00</div>
      </div>

      <div id="rec-status-msg" style="font-size:12px; color:#475569; margin-bottom:8px;">
        Explicit consent is required. Recording never starts automatically.
      </div>

      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <button id="rec-btn-start" type="button" style="padding:6px 12px; border:none; border-radius:6px; background:#dc2626; color:white; cursor:pointer; font-weight:600; font-size:12px;">Start Recording</button>
        <button id="rec-btn-pause" type="button" disabled style="padding:6px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer; font-size:12px;">Pause</button>
        <button id="rec-btn-resume" type="button" disabled style="padding:6px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer; font-size:12px;">Resume</button>
        <button id="rec-btn-stop" type="button" disabled style="padding:6px 12px; border:none; border-radius:6px; background:#0f172a; color:white; cursor:pointer; font-weight:600; font-size:12px;">Stop &amp; Save</button>
      </div>

      <progress id="rec-upload-prog" value="0" max="100" style="width:100%; margin-top:8px; display:none;"></progress>
    </div>

    <script>
      (function() {{
        const CFG = {cfg_json};
        const dotEl = document.getElementById("rec-dot");
        const stateEl = document.getElementById("rec-state");
        const timerEl = document.getElementById("rec-timer");
        const msgEl = document.getElementById("rec-status-msg");
        const btnStart = document.getElementById("rec-btn-start");
        const btnPause = document.getElementById("rec-btn-pause");
        const btnResume = document.getElementById("rec-btn-resume");
        const btnStop = document.getElementById("rec-btn-stop");
        const progEl = document.getElementById("rec-upload-prog");

        let recordingId = null;
        let stream = null;
        let recorder = null;
        let chunks = [];
        let elapsedMs = 0;
        let lastTick = 0;
        let timerId = null;

        function setRecState(st) {{
          stateEl.textContent = st;
          if (st === "RECORDING") {{
            dotEl.style.background = "#dc2626";
          }} else if (st === "PAUSED") {{
            dotEl.style.background = "#f59e0b";
          }} else if (st === "SAVED") {{
            dotEl.style.background = "#16a34a";
          }} else {{
            dotEl.style.background = "#94a3b8";
          }}
        }}

        function fmt(ms) {{
          const s = Math.floor(ms / 1000);
          return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0");
        }}

        function startClock() {{
          lastTick = Date.now();
          timerId = setInterval(() => {{
            const now = Date.now();
            elapsedMs += (now - lastTick);
            lastTick = now;
            timerEl.textContent = fmt(elapsedMs);
          }}, 500);
        }}

        function stopClock() {{
          if (timerId) {{ clearInterval(timerId); timerId = null; }}
        }}

        function cleanupStream() {{
          if (stream) {{
            stream.getTracks().forEach(t => t.stop());
            stream = null;
          }}
        }}

        if (!CFG.consentGranted) {{
          btnStart.disabled = true;
          btnStart.style.opacity = "0.5";
          msgEl.textContent = "Recording consent not granted. Check consent above if you wish to record.";
        }}

        btnStart.onclick = async () => {{
          if (!CFG.consentGranted) return;
          if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {{
            setRecState("FAILED");
            msgEl.textContent = "Browser MediaRecorder API not supported.";
            return;
          }}
          try {{
            const constraints = CFG.recordingType === "video_audio" ? {{ video: true, audio: true }} : {{ audio: true }};
            stream = await navigator.mediaDevices.getUserMedia(constraints);
          }} catch (err) {{
            setRecState("FAILED");
            msgEl.textContent = "Media permission denied or unavailable (" + err.name + "). Interview continues normally.";
            return;
          }}

          try {{
            const resp = await fetch(CFG.httpBase + "/api/v1/recordings/sessions/" + CFG.sessionId + "/start", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{
                recording_type: CFG.recordingType,
                consent_granted: true,
                candidate_session_id: CFG.candidateSessionId
              }})
            }});
            if (!resp.ok) {{
              const errJson = await resp.json().catch(() => ({{}}));
              throw new Error(errJson.detail || "Failed to start recording");
            }}
            const data = await resp.json();
            recordingId = data.id;
          }} catch (err) {{
            cleanupStream();
            setRecState("FAILED");
            msgEl.textContent = "Recording error: " + err.message;
            return;
          }}

          chunks = [];
          const mime = CFG.recordingType === "video_audio"
            ? (MediaRecorder.isTypeSupported("video/webm") ? "video/webm" : "")
            : (MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "");
          recorder = mime ? new MediaRecorder(stream, {{ mimeType: mime }}) : new MediaRecorder(stream);
          recorder.ondataavailable = (e) => {{ if (e.data && e.data.size > 0) chunks.push(e.data); }};
          recorder.onerror = () => {{
            setRecState("FAILED");
            stopClock();
            cleanupStream();
            msgEl.textContent = "MediaRecorder error occurred. Interview continues normally.";
          }};
          recorder.onstop = async () => {{
            stopClock();
            cleanupStream();
            setRecState("UPLOADING");
            progEl.style.display = "block";
            progEl.value = 35;
            const blob = new Blob(chunks, {{ type: mime || (CFG.recordingType === "video_audio" ? "video/webm" : "audio/webm") }});
            const fd = new FormData();
            fd.append("media", blob, "recording.webm");
            fd.append("duration_seconds", String((elapsedMs / 1000.0).toFixed(1)));
            fd.append("candidate_session_id", CFG.candidateSessionId);
            try {{
              const up = await fetch(CFG.httpBase + "/api/v1/recordings/" + recordingId + "/upload", {{
                method: "POST",
                body: fd
              }});
              if (!up.ok) throw new Error("Upload failed (" + up.status + ")");
              progEl.value = 100;
              setRecState("SAVED");
              msgEl.textContent = "Recording saved securely (" + (blob.size / 1024).toFixed(1) + " KB).";
            }} catch (e) {{
              setRecState("FAILED");
              msgEl.textContent = "Upload failed: " + e.message + ". Your interview answers remain safe.";
            }}
          }};

          elapsedMs = 0;
          recorder.start(1000);
          startClock();
          setRecState("RECORDING");
          msgEl.textContent = "Recording in progress (" + CFG.recordingType + ").";
          btnStart.disabled = true;
          btnPause.disabled = false;
          btnStop.disabled = false;
        }};

        btnPause.onclick = async () => {{
          if (!recorder || recorder.state !== "recording") return;
          recorder.pause();
          stopClock();
          setRecState("PAUSED");
          btnPause.disabled = true;
          btnResume.disabled = false;
          if (recordingId) {{
            fetch(CFG.httpBase + "/api/v1/recordings/" + recordingId + "/state", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{ target_state: "PAUSED", duration_seconds: elapsedMs / 1000.0, candidate_session_id: CFG.candidateSessionId }})
            }}).catch(() => {{}});
          }}
        }};

        btnResume.onclick = async () => {{
          if (!recorder || recorder.state !== "paused") return;
          recorder.resume();
          startClock();
          setRecState("RECORDING");
          btnPause.disabled = false;
          btnResume.disabled = true;
          if (recordingId) {{
            fetch(CFG.httpBase + "/api/v1/recordings/" + recordingId + "/state", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{ target_state: "RECORDING", candidate_session_id: CFG.candidateSessionId }})
            }}).catch(() => {{}});
          }}
        }};

        btnStop.onclick = async () => {{
          if (!recorder || recorder.state === "inactive") return;
          setRecState("STOPPING");
          btnPause.disabled = true;
          btnResume.disabled = true;
          btnStop.disabled = true;
          if (recordingId) {{
            await fetch(CFG.httpBase + "/api/v1/recordings/" + recordingId + "/state", {{
              method: "POST",
              headers: {{ "Content-Type": "application/json" }},
              body: JSON.stringify({{ target_state: "STOPPING", duration_seconds: elapsedMs / 1000.0, candidate_session_id: CFG.candidateSessionId }})
            }}).catch(() => {{}});
          }}
          recorder.stop();
        }};

        window.addEventListener("beforeunload", () => {{
          if (recorder && recorder.state !== "inactive") recorder.stop();
          cleanupStream();
        }});
      }})();
    </script>
    """
    components.html(html, height=175)


def render_media_player_with_transcript_seek(
    *,
    playback_url: str,
    recording_type: str,
    segments: list[dict],
) -> None:
    """Render HTML5 audio/video player (no autoplay) with clickable transcript timestamp seeking."""
    seg_json = json.dumps(segments)
    media_tag = (
        f'<video id="ms-hist-player" controls preload="metadata" style="width:100%; max-height:300px; border-radius:8px; background:#0f172a;" src="{playback_url}"></video>'
        if recording_type == "video_audio"
        else f'<audio id="ms-hist-player" controls preload="metadata" style="width:100%;" src="{playback_url}"></audio>'
    )
    html = f"""
    <div style="font-family:system-ui,-apple-system,sans-serif;">
      {media_tag}
      <div id="ms-seek-list" style="margin-top:8px; max-height:190px; overflow-y:auto; border:1px solid #e2e8f0; border-radius:8px; padding:8px; background:#ffffff;"></div>
    </div>
    <script>
      (function() {{
        const player = document.getElementById("ms-hist-player");
        const listEl = document.getElementById("ms-seek-list");
        const segs = {seg_json};
        if (!segs.length) {{
          listEl.innerHTML = "<small style='color:#64748b;'>No transcript segments available for timestamp seek.</small>";
          return;
        }}
        segs.forEach(s => {{
          const row = document.createElement("div");
          row.style.cssText = "padding:4px 6px; border-bottom:1px solid #f1f5f9; font-size:12px; cursor:pointer;";
          const ts = s.timestamp_seconds != null ? s.timestamp_seconds + "s" : "-";
          row.innerHTML = "<strong>[" + ts + "] " + s.speaker + ":</strong> " + s.text;
          if (s.timestamp_seconds != null) {{
            row.onclick = () => {{
              player.currentTime = Number(s.timestamp_seconds);
              player.play().catch(() => {{}});
            }};
          }}
          listEl.appendChild(row);
        }});
      }})();
    </script>
    """
    components.html(html, height=480 if recording_type == "video_audio" else 280)
