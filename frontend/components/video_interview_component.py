"""Two-Panel Browser WebRTC Video Interview Component (Phase 11)."""

import json
import streamlit.components.v1 as components


def render_video_interview_console(
    *,
    backend_url: str,
    session_id: str,
    question_id: str,
    candidate_session_id: str,
    language: str = "",
    consent_retain_audio: bool = False,
    initial_tts_base64: str = "",
) -> None:
    """Render two-panel WebRTC video call UI (Candidate Webcam + AI Interviewer Panel + 2-way audio)."""
    ws_base = backend_url.rstrip("/").replace("https://", "wss://").replace("http://", "ws://")
    cfg = {
        "httpBase": backend_url.rstrip("/"),
        "videoWsUrl": f"{ws_base}/api/v1/video/ws/{session_id}",
        "voiceWsUrl": f"{ws_base}/api/v1/voice/ws/{session_id}",
        "sessionId": session_id,
        "questionId": question_id,
        "candidateSessionId": candidate_session_id,
        "language": language,
        "consentRetainAudio": consent_retain_audio,
        "initialTtsBase64": initial_tts_base64,
    }
    cfg_json = json.dumps(cfg)

    html = f"""
    <div style="font-family: system-ui, -apple-system, sans-serif; border: 1px solid #cbd5e1; border-radius: 12px; padding: 14px; background: #f8fafc;">
      <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:10px;">
        <div style="display:flex; gap:8px; align-items:center; flex-wrap:wrap;">
          <span id="v-webrtc-badge" style="padding:3px 10px; border-radius:12px; font-size:12px; font-weight:600; background:#e2e8f0; color:#1e293b;">WebRTC: Disconnected</span>
          <span id="v-cam-badge" style="padding:3px 10px; border-radius:12px; font-size:12px; background:#e2e8f0; color:#1e293b;">Camera: Off</span>
          <span id="v-mic-badge" style="padding:3px 10px; border-radius:12px; font-size:12px; background:#e2e8f0; color:#1e293b;">Mic: Off</span>
          <span id="v-ai-badge" style="padding:3px 10px; border-radius:12px; font-size:12px; background:#dbeafe; color:#1e3a8a;">AI: IDLE</span>
        </div>
        <div id="v-rec-timer" style="font-family:monospace; font-size:13px; color:#475569;">Rec: 00:00</div>
      </div>

      <div id="v-privacy-note" style="font-size:12px; color:#475569; margin-bottom:10px;">
        Camera &amp; microphone are requested only when you click <strong>Join Video Call</strong>. Video frames stay local and are never sent to AI models or stored.
      </div>

      <!-- Two-Panel Video Call Layout (Phase 12 Avatar-Ready AI Panel + Candidate Webcam) -->
      <div style="display:grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 12px;">
        <!-- AI Interviewer Panel (Phase 12 Avatar Slot) -->
        <div id="v-ai-panel" style="height:240px; border-radius:10px; background:linear-gradient(135deg, #0f172a, #1e293b); color:white; display:flex; flex-direction:column; align-items:center; justify-content:center; position:relative; border:1px solid #334155;">
          <div style="width:76px; height:76px; border-radius:50%; background:#2563eb; display:flex; align-items:center; justify-content:center; font-size:28px; font-weight:700; margin-bottom:10px; border:3px solid #93c5fd;">MS</div>
          <div style="font-weight:600; font-size:15px;">MockSarthi AI Interviewer</div>
          <div id="v-ai-substatus" style="font-size:12px; color:#94a3b8; margin-top:4px;">Static Interviewer Panel (Phase 12 Avatar Slot)</div>
        </div>

        <!-- Candidate Webcam Panel -->
        <div style="height:240px; border-radius:10px; background:#0f172a; position:relative; overflow:hidden; border:1px solid #334155; display:flex; align-items:center; justify-content:center;">
          <video id="v-local-video" autoplay playsinline muted style="width:100%; height:100%; object-fit:cover; display:none; transform: scaleX(-1);"></video>
          <div id="v-cam-placeholder" style="color:#94a3b8; font-size:13px; text-align:center; padding:12px;">
            Candidate Camera Off<br><small>Click Join Video Call to preview webcam</small>
          </div>
          <div style="position:absolute; bottom:8px; left:10px; background:rgba(15,23,42,0.75); color:white; padding:2px 8px; border-radius:6px; font-size:11px;">You (Candidate)</div>
        </div>
      </div>

      <!-- Call & Media Controls -->
      <div style="display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:10px;">
        <button id="btn-join" style="padding:7px 14px; border:none; border-radius:6px; background:#2563eb; color:white; cursor:pointer; font-weight:600;">Join Video Call</button>
        <button id="btn-cam-toggle" disabled style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer;">Camera On/Off</button>
        <button id="btn-mic-toggle" disabled style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer;">Mute/Unmute Mic</button>
        <button id="btn-spk-toggle" style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer;">Speaker: On</button>
        <select id="v-cam-select" style="padding:6px 8px; border:1px solid #cbd5e1; border-radius:6px; font-size:12px; display:none;"></select>
        <select id="v-spk-select" style="padding:6px 8px; border:1px solid #cbd5e1; border-radius:6px; font-size:12px; display:none;"></select>
        <button id="btn-reconnect" disabled style="padding:7px 12px; border:1px solid #f59e0b; border-radius:6px; background:#fffbeb; color:#92400e; cursor:pointer;">Reconnect</button>
        <button id="btn-leave" disabled style="padding:7px 12px; border:none; border-radius:6px; background:#475569; color:white; cursor:pointer;">Stop Camera &amp; Mic</button>
      </div>

      <!-- Two-Way Audio Answer Controls (Reuses Phase 10 Voice Pipeline) -->
      <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:10px; padding-top:8px; border-top:1px solid #e2e8f0;">
        <button id="btn-rec-start" disabled style="padding:7px 14px; border:none; border-radius:6px; background:#059669; color:white; cursor:pointer; font-weight:600;">Record Answer</button>
        <button id="btn-rec-stop" disabled style="padding:7px 14px; border:none; border-radius:6px; background:#dc2626; color:white; cursor:pointer; font-weight:600;">Stop &amp; Transcribe</button>
        <button id="btn-ai-stop" style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer;">Stop AI Audio</button>
        <button id="btn-ai-replay" disabled style="padding:7px 12px; border:1px solid #cbd5e1; border-radius:6px; background:white; cursor:pointer;">Replay AI Audio</button>
      </div>

      <div id="v-review-box" style="display:none; margin-top:8px;">
        <label style="font-size:12px; font-weight:600; color:#334155;">Review / Edit Transcript Before Submitting:</label>
        <textarea id="v-transcript" rows="2" style="width:100%; margin-top:4px; padding:8px; border:1px solid #cbd5e1; border-radius:6px; font-family:inherit;"></textarea>
        <button id="btn-v-submit" style="margin-top:6px; padding:7px 14px; border:none; border-radius:6px; background:#16a34a; color:white; cursor:pointer; font-weight:600;">Submit Answer</button>
      </div>

      <div id="v-ai-reply" style="display:none; margin-top:10px; padding:10px; border-radius:6px; background:#eff6ff; border:1px solid #bfdbfe; font-size:13px; color:#1e3a8a;"></div>
      <audio id="v-audio-player" style="display:none;"></audio>
    </div>

    <script>
      (function() {{
        const CFG = {cfg_json};
        const webrtcBadge = document.getElementById("v-webrtc-badge");
        const camBadge = document.getElementById("v-cam-badge");
        const micBadge = document.getElementById("v-mic-badge");
        const aiBadge = document.getElementById("v-ai-badge");
        const aiSub = document.getElementById("v-ai-substatus");
        const privacyNote = document.getElementById("v-privacy-note");
        const localVideo = document.getElementById("v-local-video");
        const camPlaceholder = document.getElementById("v-cam-placeholder");
        const camSelect = document.getElementById("v-cam-select");
        const spkSelect = document.getElementById("v-spk-select");
        const recTimerEl = document.getElementById("v-rec-timer");

        const btnJoin = document.getElementById("btn-join");
        const btnCamToggle = document.getElementById("btn-cam-toggle");
        const btnMicToggle = document.getElementById("btn-mic-toggle");
        const btnSpkToggle = document.getElementById("btn-spk-toggle");
        const btnReconnect = document.getElementById("btn-reconnect");
        const btnLeave = document.getElementById("btn-leave");
        const btnRecStart = document.getElementById("btn-rec-start");
        const btnRecStop = document.getElementById("btn-rec-stop");
        const btnAiStop = document.getElementById("btn-ai-stop");
        const btnAiReplay = document.getElementById("btn-ai-replay");
        const reviewBox = document.getElementById("v-review-box");
        const transcriptEl = document.getElementById("v-transcript");
        const btnSubmit = document.getElementById("btn-v-submit");
        const aiReplyEl = document.getElementById("v-ai-reply");
        const audioEl = document.getElementById("v-audio-player");

        let localStream = null;
        let pc = null;
        let videoWs = null;
        let voiceWs = null;
        let connectionId = null;
        let mediaRecorder = null;
        let recChunks = [];
        let recStartMs = 0;
        let recTimerId = null;
        let lastVoiceTurnId = null;
        let lastAudioB64 = CFG.initialTtsBase64 || "";
        let speakerMuted = false;
        let isSubmitting = false;

        function setAiState(st) {{
          aiBadge.textContent = "AI: " + st;
          aiSub.textContent = st === "SPEAKING" ? "AI Interviewer is speaking..." : "Listening / Ready (Phase 12 Avatar Slot)";
        }}

        function playB64(b64) {{
          if (!b64) return;
          lastAudioB64 = b64;
          btnAiReplay.disabled = false;
          if (speakerMuted) return;
          audioEl.src = "data:audio/mp3;base64," + b64;
          setAiState("SPEAKING");
          audioEl.play().catch(() => {{}});
        }}
        audioEl.onended = () => setAiState("IDLE");
        btnAiStop.onclick = () => {{ audioEl.pause(); audioEl.currentTime = 0; setAiState("IDLE"); }};
        btnAiReplay.onclick = () => playB64(lastAudioB64);
        btnSpkToggle.onclick = () => {{
          speakerMuted = !speakerMuted;
          audioEl.muted = speakerMuted;
          btnSpkToggle.textContent = speakerMuted ? "Speaker: Muted" : "Speaker: On";
        }};
        if (lastAudioB64) playB64(lastAudioB64);

        function ensureVoiceWs() {{
          return new Promise((resolve, reject) => {{
            if (voiceWs && voiceWs.readyState === WebSocket.OPEN) return resolve(voiceWs);
            voiceWs = new WebSocket(CFG.voiceWsUrl);
            voiceWs.onopen = () => resolve(voiceWs);
            voiceWs.onerror = () => reject(new Error("Voice WebSocket failed"));
            voiceWs.onmessage = (evt) => {{
              const msg = JSON.parse(evt.data);
              if (msg.type === "state") setAiState(msg.state);
              if (msg.type === "transcription") {{
                setAiState("IDLE");
                lastVoiceTurnId = msg.data.voice_turn_id;
                transcriptEl.value = msg.data.transcription.transcript || "";
                reviewBox.style.display = "block";
                isSubmitting = false;
                btnSubmit.disabled = false;
              }}
              if (msg.type === "turn_result") {{
                setAiState("IDLE");
                isSubmitting = false;
                btnSubmit.disabled = true;
                reviewBox.style.display = "none";
                const turn = msg.data.interview_turn;
                if (turn.active_question && turn.active_question.id) CFG.questionId = turn.active_question.id;
                aiReplyEl.style.display = "block";
                aiReplyEl.innerHTML = "<strong>AI Interviewer:</strong> " + turn.interviewer_utterance.text + "<br><small>Click <strong>Sync Video Session</strong> below to refresh progress &amp; next question.</small>";
                if (msg.data.tts_audio_base64) playB64(msg.data.tts_audio_base64);
              }}
              if (msg.type === "error") {{
                setAiState("ERROR");
                isSubmitting = false;
                btnSubmit.disabled = false;
                privacyNote.textContent = "Audio error: " + msg.detail;
              }}
            }};
          }});
        }}

        function sendVideoState(extra) {{
          if (!videoWs || videoWs.readyState !== WebSocket.OPEN) return;
          const vTrack = localStream ? localStream.getVideoTracks()[0] : null;
          const aTrack = localStream ? localStream.getAudioTracks()[0] : null;
          videoWs.send(JSON.stringify(Object.assign({{
            type: "media_state",
            connection_id: connectionId,
            webrtc_state: pc ? pc.connectionState : "disconnected",
            ice_connection_state: pc ? pc.iceConnectionState : "closed",
            signaling_state: pc ? pc.signalingState : "closed",
            camera_available: !!vTrack,
            camera_enabled: !!(vTrack && vTrack.enabled),
            mic_available: !!aTrack,
            mic_muted: !(aTrack && aTrack.enabled),
            candidate_session_id: CFG.candidateSessionId
          }}, extra || {{}})));
        }}

        async function setupPeerConnection(isReconnect) {{
          if (typeof RTCPeerConnection === "undefined") {{
            webrtcBadge.textContent = "WebRTC: Unsupported";
            privacyNote.textContent = "This browser does not support WebRTC. Switch to Voice or Text Mode.";
            return;
          }}
          if (videoWs && (videoWs.readyState === WebSocket.OPEN || videoWs.readyState === WebSocket.CONNECTING)) {{
            videoWs.close();
          }}
          const cfgResp = await fetch(CFG.httpBase + "/api/v1/video/config");
          const rtcCfg = await cfgResp.json();
          if (pc) pc.close();
          pc = new RTCPeerConnection({{
            iceServers: rtcCfg.ice_servers || [],
            iceTransportPolicy: rtcCfg.ice_transport_policy || "all"
          }});

          if (localStream) {{
            localStream.getTracks().forEach(track => pc.addTrack(track, localStream));
          }}

          pc.onicecandidate = (evt) => {{
            if (evt.candidate && videoWs && videoWs.readyState === WebSocket.OPEN) {{
              videoWs.send(JSON.stringify({{
                type: "ice_candidate",
                connection_id: connectionId,
                candidate: evt.candidate.candidate,
                sdp_mid: evt.candidate.sdpMid,
                sdp_mline_index: evt.candidate.sdpMLineIndex,
                candidate_session_id: CFG.candidateSessionId
              }}));
            }}
          }};

          pc.onconnectionstatechange = () => {{
            const st = pc.connectionState || "new";
            webrtcBadge.textContent = "WebRTC: " + st;
            sendVideoState({{ webrtc_state: st }});
          }};

          pc.oniceconnectionstatechange = () => {{
            const ist = pc.iceConnectionState || "new";
            if (ist === "connected" || ist === "completed") {{
              webrtcBadge.textContent = "WebRTC: connected";
              sendVideoState({{ webrtc_state: "connected", ice_connection_state: ist }});
            }} else if (ist === "failed" || ist === "disconnected") {{
              webrtcBadge.textContent = "WebRTC: " + ist;
              sendVideoState({{ webrtc_state: ist, ice_connection_state: ist, interruption_status: "ice_" + ist }});
            }}
          }};

          videoWs = new WebSocket(CFG.videoWsUrl);
          videoWs.onopen = async () => {{
            if (isReconnect) {{
              sendVideoState({{ reconnect_attempt: true, webrtc_state: "connecting" }});
            }}
            const offer = await pc.createOffer({{ iceRestart: !!isReconnect }});
            await pc.setLocalDescription(offer);
            const vTrack = localStream ? localStream.getVideoTracks()[0] : null;
            const aTrack = localStream ? localStream.getAudioTracks()[0] : null;
            videoWs.send(JSON.stringify({{
              type: "offer",
              sdp: offer.sdp,
              camera_available: !!vTrack,
              camera_enabled: !!(vTrack && vTrack.enabled),
              mic_available: !!aTrack,
              mic_muted: !(aTrack && aTrack.enabled),
              candidate_session_id: CFG.candidateSessionId
            }}));
          }};
          videoWs.onmessage = async (evt) => {{
            const msg = JSON.parse(evt.data);
            if (msg.type === "answer") {{
              connectionId = msg.data.connection_id;
              await pc.setRemoteDescription({{ type: "answer", sdp: msg.data.sdp }});
              webrtcBadge.textContent = "WebRTC: connected";
              sendVideoState({{ webrtc_state: "connected", signaling_state: "stable" }});
            }} else if (msg.type === "error") {{
              privacyNote.textContent = "Signaling error: " + msg.detail;
            }}
          }};
        }}

        async function populateCameras() {{
          if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) return;
          const devices = await navigator.mediaDevices.enumerateDevices();
          const cams = devices.filter(d => d.kind === "videoinput");
          if (cams.length > 1) {{
            camSelect.innerHTML = "";
            cams.forEach((c, idx) => {{
              const opt = document.createElement("option");
              opt.value = c.deviceId;
              opt.text = c.label || ("Camera " + (idx + 1));
              camSelect.appendChild(opt);
            }});
            camSelect.style.display = "inline-block";
          }}
          const spks = devices.filter(d => d.kind === "audiooutput");
          if (spks.length > 1 && typeof audioEl.setSinkId === "function") {{
            spkSelect.innerHTML = "";
            spks.forEach((s, idx) => {{
              const opt = document.createElement("option");
              opt.value = s.deviceId;
              opt.text = s.label || ("Speaker " + (idx + 1));
              spkSelect.appendChild(opt);
            }});
            spkSelect.style.display = "inline-block";
            spkSelect.onchange = () => audioEl.setSinkId(spkSelect.value).catch(() => {{}});
          }}
        }}

        async function startMedia(deviceId) {{
          if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {{
            privacyNote.textContent = "Browser media APIs unsupported. Switch to Text Mode.";
            return;
          }}
          const videoConstraint = deviceId ? {{ deviceId: {{ exact: deviceId }} }} : true;
          try {{
            localStream = await navigator.mediaDevices.getUserMedia({{ video: videoConstraint, audio: true }});
          }} catch (err) {{
            // Try audio-only fallback if camera denied/unavailable
            try {{
              localStream = await navigator.mediaDevices.getUserMedia({{ video: false, audio: true }});
              camBadge.textContent = "Camera: Unavailable";
              privacyNote.textContent = "Camera unavailable or denied (" + err.name + "). Audio-only fallback active.";
            }} catch (err2) {{
              camBadge.textContent = "Camera: Denied";
              micBadge.textContent = "Mic: Denied";
              privacyNote.textContent = "Camera & Mic denied (" + err2.name + "). Please switch to Text Mode.";
              return;
            }}
          }}

          const vTracks = localStream.getVideoTracks();
          const aTracks = localStream.getAudioTracks();
          if (vTracks.length > 0) {{
            localVideo.srcObject = localStream;
            localVideo.style.display = "block";
            camPlaceholder.style.display = "none";
            camBadge.textContent = "Camera: Active";
            vTracks[0].onended = () => {{ camBadge.textContent = "Camera: Disconnected"; sendVideoState({{ camera_available: false, camera_enabled: false }}); }};
          }} else {{
            localVideo.style.display = "none";
            camPlaceholder.style.display = "block";
          }}
          if (aTracks.length > 0) {{
            micBadge.textContent = "Mic: Active";
            aTracks[0].onended = () => {{ micBadge.textContent = "Mic: Disconnected"; sendVideoState({{ mic_available: false, mic_muted: true }}); }};
          }}

          btnCamToggle.disabled = vTracks.length === 0;
          btnMicToggle.disabled = aTracks.length === 0;
          btnRecStart.disabled = aTracks.length === 0;
          btnReconnect.disabled = false;
          btnLeave.disabled = false;

          await populateCameras();
          await setupPeerConnection(false);
        }}

        function cleanupMedia() {{
          if (localStream) {{
            localStream.getTracks().forEach(t => t.stop());
            localStream = null;
          }}
          if (pc) {{
            pc.close();
            pc = null;
          }}
          sendVideoState({{ webrtc_state: "closed", camera_enabled: false, mic_muted: true }});
          if (videoWs && videoWs.readyState === WebSocket.OPEN) videoWs.close();
          if (voiceWs && voiceWs.readyState === WebSocket.OPEN) voiceWs.close();
          localVideo.srcObject = null;
          localVideo.style.display = "none";
          camPlaceholder.style.display = "block";
          camBadge.textContent = "Camera: Off";
          micBadge.textContent = "Mic: Off";
          webrtcBadge.textContent = "WebRTC: Closed";
          btnRecStart.disabled = true;
        }}

        btnJoin.onclick = () => startMedia(null);
        btnLeave.onclick = () => cleanupMedia();
        btnReconnect.onclick = () => setupPeerConnection(true);
        camSelect.onchange = () => {{
          if (localStream) localStream.getTracks().forEach(t => t.stop());
          startMedia(camSelect.value);
        }};

        btnCamToggle.onclick = () => {{
          if (!localStream) return;
          const vt = localStream.getVideoTracks()[0];
          if (!vt) return;
          vt.enabled = !vt.enabled;
          localVideo.style.display = vt.enabled ? "block" : "none";
          camPlaceholder.style.display = vt.enabled ? "none" : "block";
          camBadge.textContent = vt.enabled ? "Camera: Active" : "Camera: Off";
          sendVideoState({{ camera_enabled: vt.enabled }});
        }};

        btnMicToggle.onclick = () => {{
          if (!localStream) return;
          const at = localStream.getAudioTracks()[0];
          if (!at) return;
          at.enabled = !at.enabled;
          micBadge.textContent = at.enabled ? "Mic: Active" : "Mic: Muted";
          sendVideoState({{ mic_muted: !at.enabled }});
        }};

        btnRecStart.onclick = async () => {{
          if (!localStream || !localStream.getAudioTracks().length) return;
          await ensureVoiceWs();
          const audioOnly = new MediaStream(localStream.getAudioTracks());
          recChunks = [];
          const mime = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
          mediaRecorder = mime ? new MediaRecorder(audioOnly, {{ mimeType: mime }}) : new MediaRecorder(audioOnly);
          mediaRecorder.ondataavailable = (e) => {{ if (e.data && e.data.size > 0) recChunks.push(e.data); }};
          mediaRecorder.onstop = async () => {{
            clearInterval(recTimerId);
            const blob = new Blob(recChunks, {{ type: mime || "audio/webm" }});
            const durSec = (Date.now() - recStartMs) / 1000.0;
            const reader = new FileReader();
            reader.onloadend = async () => {{
              const b64 = String(reader.result || "").split(",")[1] || "";
              const sock = await ensureVoiceWs();
              sock.send(JSON.stringify({{
                type: "start_audio",
                format: "webm",
                language: CFG.language || null,
                consent_retain_audio: CFG.consentRetainAudio,
                idempotency_key: "vid-" + CFG.questionId + "-" + Date.now(),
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
            recTimerEl.textContent = "Rec: " + String(Math.floor(s/60)).padStart(2,"0") + ":" + String(s%60).padStart(2,"0");
          }}, 500);
          mediaRecorder.start(250);
          setAiState("LISTENING");
          btnRecStart.disabled = true;
          btnRecStop.disabled = false;
        }};

        btnRecStop.onclick = () => {{
          if (mediaRecorder && mediaRecorder.state !== "inactive") {{
            setAiState("TRANSCRIBING");
            mediaRecorder.stop();
          }}
          btnRecStart.disabled = false;
          btnRecStop.disabled = true;
        }};

        btnSubmit.onclick = async () => {{
          if (isSubmitting) return;
          const txt = (transcriptEl.value || "").trim();
          if (!txt) return;
          isSubmitting = true;
          btnSubmit.disabled = true;
          setAiState("AI_THINKING");
          const sock = await ensureVoiceWs();
          sock.send(JSON.stringify({{
            type: "submit_transcript",
            voice_turn_id: lastVoiceTurnId,
            question_id: CFG.questionId,
            transcript_text: txt,
            generate_tts: true,
            candidate_session_id: CFG.candidateSessionId
          }}));
        }};

        window.addEventListener("beforeunload", cleanupMedia);
        window.addEventListener("pagehide", cleanupMedia);
      }})();
    </script>
    """
    components.html(html, height=580)
