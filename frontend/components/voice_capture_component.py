"""Browser-side WebSocket + Web Audio API + MediaRecorder Voice Console (Phases 10 & 12)."""

import json
import streamlit.components.v1 as components

from frontend.components.ai_visual_engine import (
    get_ai_visual_engine_js,
    get_ai_visual_panel_html,
)


def render_voice_console(
    *,
    backend_url: str,
    session_id: str,
    question_id: str,
    candidate_session_id: str,
    language: str = "",
    consent_retain_audio: bool = False,
    initial_tts_base64: str = "",
    visual_mode: str = "avatar",
) -> None:
    """Render AI Avatar / Voice Visualizer + real-time microphone capture & TTS playback."""
    ws_url = backend_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    ws_endpoint = f"{ws_url}/api/v1/voice/ws/{session_id}"
    visual_panel_html = get_ai_visual_panel_html(initial_mode=visual_mode, panel_height=220)
    visual_engine_js = get_ai_visual_engine_js(
        audio_element_id="ms-audio-player",
        session_id=session_id,
        default_mode=visual_mode,
    )

    cfg = {
        "wsUrl": ws_endpoint,
        "sessionId": session_id,
        "questionId": question_id,
        "candidateSessionId": candidate_session_id,
        "language": language,
        "consentRetainAudio": consent_retain_audio,
        "initialTtsBase64": initial_tts_base64,
    }
    cfg_json = json.dumps(cfg)

    html = f"""
    <div style="font-family: system-ui, -apple-system, sans-serif; border: 1px solid #d0d7de; border-radius: 10px; padding: 14px; background: #f8fafc;">
      <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
        <div>
          <strong>MockSarthi AI Voice Interviewer</strong>
          <span id="ms-state" style="margin-left:8px; padding:2px 8px; border-radius:12px; font-size:12px; background:#e2e8f0; color:#1e293b;">IDLE</span>
        </div>
        <div id="ms-timer" style="font-family:monospace; font-size:13px; color:#475569;">00:00</div>
      </div>

      <div id="ms-mic-status" style="font-size:12px; color:#475569; margin-bottom:8px;">
        Microphone permission is requested only when you click <strong>Start Recording</strong>. Audio is not recorded in the background.
      </div>

      <div style="margin-bottom:10px;">
        {visual_panel_html}
      </div>

      <canvas id="ms-viz" width="540" height="36" style="width:100%; height:36px; background:#0f172a; border-radius:6px; margin-bottom:10px;"></canvas>

      <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px;">
        <button id="btn-start" style="padding:7px 14px; border:none; border-radius:6px; background:#2563eb; color:white; cursor:pointer; font-weight:600;">Start Recording</button>
        <button id="btn-stop" disabled style="padding:7px 14px; border:none; border-radius:6px; background:#dc2626; color:white; cursor:pointer; font-weight:600; opacity:0.5;">Stop &amp; Transcribe</button>
        <button id="btn-stop-audio" style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; color:#1e293b; cursor:pointer;">Stop AI Voice</button>
        <button id="btn-replay-audio" disabled style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; color:#1e293b; cursor:pointer; opacity:0.5;">Replay AI Voice</button>
      </div>

      <div id="ms-review-box" style="display:none; margin-top:8px;">
        <label style="font-size:12px; font-weight:600; color:#334155;">Review / Edit Transcript Before Submitting:</label>
        <textarea id="ms-transcript" rows="3" style="width:100%; margin-top:4px; padding:8px; border:1px solid #cbd5e1; border-radius:6px; font-family:inherit;"></textarea>
        <button id="btn-submit" style="margin-top:6px; padding:7px 14px; border:none; border-radius:6px; background:#16a34a; color:white; cursor:pointer; font-weight:600;">Submit Voice Answer</button>
      </div>

      <div id="ms-ai-reply" style="display:none; margin-top:10px; padding:10px; border-radius:6px; background:#eff6ff; border:1px solid #bfdbfe; font-size:13px; color:#1e3a8a;"></div>
      <audio id="ms-audio-player" style="display:none;"></audio>
    </div>

    <script>
      (function() {{
        const CFG = {cfg_json};
        const stateEl = document.getElementById("ms-state");
        const micStatusEl = document.getElementById("ms-mic-status");
        const timerEl = document.getElementById("ms-timer");
        const canvas = document.getElementById("ms-viz");
        const ctx = canvas.getContext("2d");
        const btnStart = document.getElementById("btn-start");
        const btnStop = document.getElementById("btn-stop");
        const btnStopAudio = document.getElementById("btn-stop-audio");
        const btnReplay = document.getElementById("btn-replay-audio");
        const reviewBox = document.getElementById("ms-review-box");
        const transcriptEl = document.getElementById("ms-transcript");
        const btnSubmit = document.getElementById("btn-submit");
        const aiReplyEl = document.getElementById("ms-ai-reply");
        const audioEl = document.getElementById("ms-audio-player");

        let ws = null;
        let mediaStream = null;
        let mediaRecorder = null;
        let audioCtx = null;
        let analyser = null;
        let rafId = null;
        let recTimerId = null;
        let recStartMs = 0;
        let recordedChunks = [];
        let lastVoiceTurnId = null;
        let lastAudioB64 = CFG.initialTtsBase64 || "";
        let isSubmitting = false;

        function setState(st) {{
          stateEl.textContent = st;
          if (window.MockSarthiVisuals) window.MockSarthiVisuals.setVisualState(st);
        }}

        function drawIdle() {{
          ctx.fillStyle = "#0f172a";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
        }}
        drawIdle();

        function playBase64Mp3(b64) {{
          if (!b64) return;
          lastAudioB64 = b64;
          btnReplay.disabled = false;
          btnReplay.style.opacity = "1";
          audioEl.src = "data:audio/mp3;base64," + b64;
          setState("SPEAKING");
          audioEl.play().catch(() => {{}});
        }}

        audioEl.onended = () => setState("IDLE");
        btnStopAudio.onclick = () => {{ audioEl.pause(); audioEl.currentTime = 0; setState("IDLE"); }};
        btnReplay.onclick = () => playBase64Mp3(lastAudioB64);

        if (lastAudioB64) {{
          playBase64Mp3(lastAudioB64);
        }}

        function ensureWs() {{
          return new Promise((resolve, reject) => {{
            if (ws && ws.readyState === WebSocket.OPEN) return resolve(ws);
            ws = new WebSocket(CFG.wsUrl);
            ws.onopen = () => resolve(ws);
            ws.onerror = () => reject(new Error("WebSocket connection failed"));
            ws.onmessage = (evt) => {{
              const msg = JSON.parse(evt.data);
              if (msg.type === "state") setState(msg.state);
              if (msg.type === "transcription") {{
                setState("IDLE");
                lastVoiceTurnId = msg.data.voice_turn_id;
                transcriptEl.value = msg.data.transcription.transcript || "";
                reviewBox.style.display = "block";
                isSubmitting = false;
                btnSubmit.disabled = false;
              }}
              if (msg.type === "turn_result") {{
                setState("IDLE");
                isSubmitting = false;
                btnSubmit.disabled = true;
                reviewBox.style.display = "none";
                const turn = msg.data.interview_turn;
                if (turn.active_question && turn.active_question.id) {{
                  CFG.questionId = turn.active_question.id;
                }}
                aiReplyEl.style.display = "block";
                aiReplyEl.innerHTML = "<strong>AI Interviewer:</strong> " + turn.interviewer_utterance.text + "<br><small>You can record your next answer directly or click <strong>Sync Voice Session</strong> below to refresh full history.</small>";
                if (msg.data.tts_audio_base64) {{
                  playBase64Mp3(msg.data.tts_audio_base64);
                }}
              }}
              if (msg.type === "error") {{
                setState("ERROR");
                isSubmitting = false;
                btnSubmit.disabled = false;
                micStatusEl.textContent = "Error: " + msg.detail;
              }}
            }};
          }});
        }}

        function drawViz() {{
          if (!analyser) return;
          const data = new Uint8Array(analyser.frequencyBinCount);
          analyser.getByteFrequencyData(data);
          ctx.fillStyle = "#0f172a";
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          const avg = data.reduce((a, b) => a + b, 0) / data.length;
          const width = Math.min(canvas.width, (avg / 128) * canvas.width);
          ctx.fillStyle = "#22c55e";
          ctx.fillRect(0, 8, width, 20);
          rafId = requestAnimationFrame(drawViz);
        }}

        btnStart.onclick = async () => {{
          if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || typeof MediaRecorder === "undefined") {{
            micStatusEl.textContent = "Browser audio API unsupported. Please switch to Text Mode.";
            setState("ERROR");
            return;
          }}
          try {{
            mediaStream = await navigator.mediaDevices.getUserMedia({{ audio: true }});
            micStatusEl.textContent = "Microphone active (granted). Speak your answer clearly.";
            mediaStream.getAudioTracks().forEach(t => {{
              t.onended = () => {{
                micStatusEl.textContent = "Microphone disconnected. Please reconnect or switch to Text Mode.";
                setState("ERROR");
              }};
            }});
          }} catch (err) {{
            micStatusEl.textContent = "Microphone permission denied or unavailable (" + err.name + "). Use Text Mode fallback.";
            setState("ERROR");
            return;
          }}

          try {{
            await ensureWs();
          }} catch (e) {{
            micStatusEl.textContent = "WebSocket unavailable; use the Streamlit Mic fallback below.";
            setState("ERROR");
            return;
          }}

          audioCtx = new (window.AudioContext || window.webkitAudioContext)();
          const src = audioCtx.createMediaStreamSource(mediaStream);
          analyser = audioCtx.createAnalyser();
          analyser.fftSize = 64;
          src.connect(analyser);
          if (window.MockSarthiVisuals) window.MockSarthiVisuals.attachMicStream(mediaStream);
          drawViz();

          recordedChunks = [];
          const mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
          mediaRecorder = mime ? new MediaRecorder(mediaStream, {{ mimeType: mime }}) : new MediaRecorder(mediaStream);
          mediaRecorder.ondataavailable = (e) => {{ if (e.data && e.data.size > 0) recordedChunks.push(e.data); }};
          mediaRecorder.onstop = async () => {{
            cancelAnimationFrame(rafId);
            clearInterval(recTimerId);
            drawIdle();
            if (mediaStream) mediaStream.getTracks().forEach(t => t.stop());
            if (audioCtx) audioCtx.close().catch(() => {{}});

            const blob = new Blob(recordedChunks, {{ type: mime || "audio/webm" }});
            const durSec = (Date.now() - recStartMs) / 1000.0;
            const reader = new FileReader();
            reader.onloadend = async () => {{
              const b64 = String(reader.result || "").split(",")[1] || "";
              const sock = await ensureWs();
              sock.send(JSON.stringify({{
                type: "start_audio",
                format: "webm",
                language: CFG.language || null,
                consent_retain_audio: CFG.consentRetainAudio,
                idempotency_key: "ws-" + CFG.questionId + "-" + Date.now(),
                candidate_session_id: CFG.candidateSessionId
              }}));
              sock.send(JSON.stringify({{ type: "audio_chunk", data: b64 }}));
              sock.send(JSON.stringify({{ type: "end_audio", duration_seconds: durSec }}));
            }};
            reader.readAsDataURL(blob);
          }};

          recStartMs = Date.now();
          recTimerId = setInterval(() => {{
            const s = Math.floor((Date.now() - recStartMs) / 1000);
            const mm = String(Math.floor(s / 60)).padStart(2, "0");
            const ss = String(s % 60).padStart(2, "0");
            timerEl.textContent = mm + ":" + ss;
          }}, 500);

          mediaRecorder.start(250);
          setState("LISTENING");
          btnStart.disabled = true;
          btnStart.style.opacity = "0.5";
          btnStop.disabled = false;
          btnStop.style.opacity = "1";
        }};

        btnStop.onclick = () => {{
          if (mediaRecorder && mediaRecorder.state !== "inactive") {{
            setState("TRANSCRIBING");
            mediaRecorder.stop();
          }}
          btnStart.disabled = false;
          btnStart.style.opacity = "1";
          btnStop.disabled = true;
          btnStop.style.opacity = "0.5";
        }};

        btnSubmit.onclick = async () => {{
          if (isSubmitting) return;
          const txt = (transcriptEl.value || "").trim();
          if (!txt) return;
          isSubmitting = true;
          btnSubmit.disabled = true;
          setState("AI_THINKING");
          const sock = await ensureWs();
          sock.send(JSON.stringify({{
            type: "submit_transcript",
            voice_turn_id: lastVoiceTurnId,
            question_id: CFG.questionId,
            transcript_text: txt,
            generate_tts: true,
            candidate_session_id: CFG.candidateSessionId
          }}));
        }};
      }})();
    </script>
    <script>{visual_engine_js}</script>
    <script>
      window.addEventListener("beforeunload", () => {{ if (window.MockSarthiVisuals) window.MockSarthiVisuals.cleanup(); }});
    </script>
    """
    components.html(html, height=580)
