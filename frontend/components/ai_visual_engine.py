"""Shared AI Avatar & Real-Time Voice Visualizer Engine (Phase 12)."""

import json


def get_ai_visual_panel_html(
    *,
    initial_mode: str = "avatar",
    panel_height: int = 240,
) -> str:
    """Return HTML for the AI Interviewer panel supporting AI Avatar and Voice Visualizer modes."""
    avatar_display = "flex" if initial_mode != "visualizer" else "none"
    viz_display = "flex" if initial_mode == "visualizer" else "none"
    av_btn_bg = "#2563eb" if initial_mode != "visualizer" else "rgba(255,255,255,0.08)"
    vz_btn_bg = "#2563eb" if initial_mode == "visualizer" else "rgba(255,255,255,0.08)"

    return f"""
    <div id="ms-ai-visual-panel" style="height:{panel_height}px; border-radius:10px; background:linear-gradient(135deg, #0f172a, #1e293b); color:white; display:flex; flex-direction:column; justify-content:space-between; position:relative; border:1px solid #334155; padding:10px; box-sizing:border-box; overflow:hidden;">
      <div style="display:flex; justify-content:space-between; align-items:center; z-index:2;">
        <div style="display:flex; gap:4px; background:rgba(15,23,42,0.75); padding:3px; border-radius:8px; border:1px solid #334155;">
          <button id="btn-mode-avatar" type="button" style="border:none; border-radius:6px; padding:3px 9px; font-size:11px; font-weight:600; color:white; background:{av_btn_bg}; cursor:pointer;">AI Avatar</button>
          <button id="btn-mode-visualizer" type="button" style="border:none; border-radius:6px; padding:3px 9px; font-size:11px; font-weight:600; color:white; background:{vz_btn_bg}; cursor:pointer;">Voice Visualizer</button>
        </div>
        <span id="ms-visual-state-pill" style="padding:2px 8px; border-radius:10px; font-size:11px; font-weight:600; background:#1e3a8a; color:#bfdbfe;">IDLE</span>
      </div>

      <!-- A. Professional AI Avatar View -->
      <div id="ms-avatar-view" style="display:{avatar_display}; flex:1; flex-direction:column; align-items:center; justify-content:center; position:relative;">
        <div id="ms-avatar-halo" style="width:124px; height:124px; border-radius:50%; display:flex; align-items:center; justify-content:center; transition: box-shadow 0.2s ease, transform 0.25s ease; box-shadow: 0 0 0 3px rgba(59,130,246,0.45);">
          <svg id="ms-avatar-svg" viewBox="0 0 120 120" width="114" height="114" aria-label="MockSarthi AI Interviewer Avatar">
            <defs>
              <linearGradient id="msSuitGrad" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stop-color="#1e3a8a"/>
                <stop offset="100%" stop-color="#172554"/>
              </linearGradient>
            </defs>
            <circle cx="60" cy="60" r="58" fill="#0f172a" stroke="#3b82f6" stroke-width="2"/>
            <!-- Shoulders / Suit -->
            <path d="M22 108 C24 85, 40 78, 60 78 C80 78, 96 85, 98 108 Z" fill="url(#msSuitGrad)"/>
            <polygon points="54,78 66,78 62,98 58,98" fill="#60a5fa"/>
            <!-- Head -->
            <g id="ms-avatar-head" style="transform-origin: 60px 52px; transition: transform 0.15s ease;">
              <rect x="53" y="68" width="14" height="13" rx="5" fill="#e2b99b"/>
              <ellipse cx="60" cy="48" rx="22" ry="26" fill="#f1cbb1"/>
              <!-- Hair -->
              <path d="M38 44 C38 24, 82 24, 82 44 C78 34, 68 31, 60 31 C52 31, 42 34, 38 44 Z" fill="#1e293b"/>
              <!-- Eyes -->
              <ellipse id="ms-eye-l" cx="51" cy="47" rx="2.7" ry="2.8" fill="#0f172a"/>
              <ellipse id="ms-eye-r" cx="69" cy="47" rx="2.7" ry="2.8" fill="#0f172a"/>
              <!-- Amplitude-Driven Mouth (fallback from audio energy; not phoneme visemes) -->
              <ellipse id="ms-avatar-mouth" cx="60" cy="61" rx="6.5" ry="1.4" fill="#7f1d1d"/>
            </g>
          </svg>
        </div>
        <div id="ms-avatar-caption" style="font-size:11px; color:#94a3b8; margin-top:4px;">MockSarthi AI Interviewer</div>
      </div>

      <!-- B. Audio-Reactive Voice Visualizer View -->
      <div id="ms-visualizer-view" style="display:{viz_display}; flex:1; flex-direction:column; align-items:center; justify-content:center; width:100%;">
        <canvas id="ms-ai-viz-canvas" width="360" height="110" style="width:100%; max-width:360px; height:110px; border-radius:8px; background:#020617; border:1px solid #1e293b;"></canvas>
        <div id="ms-viz-caption" style="font-size:11px; color:#94a3b8; margin-top:6px;">Audio-Reactive Voice Visualizer</div>
      </div>

      <div style="font-size:10px; color:#64748b; text-align:center; z-index:2;">
        Lip movement uses real-time audio amplitude (no facial recognition or video upload)
      </div>
    </div>
    """


def get_ai_visual_engine_js(
    *,
    audio_element_id: str,
    session_id: str,
    default_mode: str = "avatar",
) -> str:
    """Return modular JS controller synchronizing AI Avatar & Voice Visualizer with real TTS/mic audio."""
    cfg_json = json.dumps(
        {
            "audioElementId": audio_element_id,
            "sessionId": session_id,
            "defaultMode": default_mode if default_mode in {"avatar", "visualizer"} else "avatar",
        }
    )

    return f"""
    (function() {{
      const VCFG = {cfg_json};
      const storageKey = "ms_visual_mode_" + VCFG.sessionId;
      const btnAv = document.getElementById("btn-mode-avatar");
      const btnVz = document.getElementById("btn-mode-visualizer");
      const avView = document.getElementById("ms-avatar-view");
      const vzView = document.getElementById("ms-visualizer-view");
      const statePill = document.getElementById("ms-visual-state-pill");
      const halo = document.getElementById("ms-avatar-halo");
      const headEl = document.getElementById("ms-avatar-head");
      const mouthEl = document.getElementById("ms-avatar-mouth");
      const eyeL = document.getElementById("ms-eye-l");
      const eyeR = document.getElementById("ms-eye-r");
      const avCaption = document.getElementById("ms-avatar-caption");
      const vizCaption = document.getElementById("ms-viz-caption");
      const vizCanvas = document.getElementById("ms-ai-viz-canvas");
      const vizCtx = vizCanvas ? vizCanvas.getContext("2d") : null;
      const audioEl = document.getElementById(VCFG.audioElementId);

      let currentMode = VCFG.defaultMode;
      try {{
        const saved = window.localStorage.getItem(storageKey);
        if (saved === "avatar" || saved === "visualizer") currentMode = saved;
      }} catch (e) {{}}

      let visualState = "IDLE";
      let audioCtx = null;
      let ttsSource = null;
      let ttsAnalyser = null;
      let micAnalyser = null;
      let micSource = null;
      let rafId = null;
      let blinkTimer = null;
      let phaseTick = 0;

      function applyModeUI() {{
        if (!avView || !vzView) return;
        avView.style.display = currentMode === "avatar" ? "flex" : "none";
        vzView.style.display = currentMode === "visualizer" ? "flex" : "none";
        if (btnAv) btnAv.style.background = currentMode === "avatar" ? "#2563eb" : "rgba(255,255,255,0.08)";
        if (btnVz) btnVz.style.background = currentMode === "visualizer" ? "#2563eb" : "rgba(255,255,255,0.08)";
      }}

      function setVisualMode(mode) {{
        if (mode !== "avatar" && mode !== "visualizer") return;
        currentMode = mode;
        try {{ window.localStorage.setItem(storageKey, mode); }} catch (e) {{}}
        applyModeUI();
      }}

      if (btnAv) btnAv.onclick = () => setVisualMode("avatar");
      if (btnVz) btnVz.onclick = () => setVisualMode("visualizer");
      applyModeUI();

      function setVisualState(st) {{
        visualState = st || "IDLE";
        if (statePill) {{
          statePill.textContent = visualState;
          const colors = {{
            IDLE: ["#1e293b", "#cbd5e1"],
            LISTENING: ["#065f46", "#6ee7b7"],
            THINKING: ["#92400e", "#fde68a"],
            AI_THINKING: ["#92400e", "#fde68a"],
            TRANSCRIBING: ["#92400e", "#fde68a"],
            SPEAKING: ["#1d4ed8", "#dbeafe"],
            PAUSED: ["#475569", "#e2e8f0"],
            DISCONNECTED: ["#7f1d1d", "#fecaca"],
            ERROR: ["#7f1d1d", "#fecaca"],
          }};
          const pair = colors[visualState] || colors.IDLE;
          statePill.style.background = pair[0];
          statePill.style.color = pair[1];
        }}
        if (avCaption) {{
          const labels = {{
            SPEAKING: "AI Interviewer Speaking",
            LISTENING: "Listening to Candidate",
            THINKING: "Thinking / Evaluating...",
            AI_THINKING: "Thinking / Evaluating...",
            TRANSCRIBING: "Transcribing Speech...",
            PAUSED: "Interview Paused",
            DISCONNECTED: "Connection Interrupted",
          }};
          avCaption.textContent = labels[visualState] || "MockSarthi AI Interviewer";
        }}
        if (vizCaption) {{
          vizCaption.textContent = "State: " + visualState + " (Audio-Reactive)";
        }}
      }}

      function ensureTtsAnalyser() {{
        if (!audioEl || ttsAnalyser) return;
        try {{
          const AC = window.AudioContext || window.webkitAudioContext;
          if (!AC) return;
          if (!audioCtx) audioCtx = new AC();
          if (audioCtx.state === "suspended") audioCtx.resume().catch(() => {{}});
          ttsSource = audioCtx.createMediaElementSource(audioEl);
          ttsAnalyser = audioCtx.createAnalyser();
          ttsAnalyser.fftSize = 64;
          ttsSource.connect(ttsAnalyser);
          ttsAnalyser.connect(audioCtx.destination);
        }} catch (e) {{
          ttsAnalyser = null;
        }}
      }}

      function attachMicStream(stream) {{
        try {{
          const AC = window.AudioContext || window.webkitAudioContext;
          if (!AC || !stream) return;
          if (!audioCtx) audioCtx = new AC();
          if (micSource) {{ try {{ micSource.disconnect(); }} catch (e) {{}} }}
          micSource = audioCtx.createMediaStreamSource(stream);
          micAnalyser = audioCtx.createAnalyser();
          micAnalyser.fftSize = 64;
          micSource.connect(micAnalyser);
        }} catch (e) {{
          micAnalyser = null;
        }}
      }}

      function renderFrame() {{
        phaseTick += 0.08;
        let energy = 0;
        let freqData = null;

        const activeAnalyser =
          (visualState === "SPEAKING" && ttsAnalyser) ? ttsAnalyser :
          (visualState === "LISTENING" && micAnalyser) ? micAnalyser : null;

        if (activeAnalyser) {{
          freqData = new Uint8Array(activeAnalyser.frequencyBinCount);
          activeAnalyser.getByteFrequencyData(freqData);
          // Focus on speech-band bins (lower ~50% of FFT bins) for responsive vocal lip-sync
          const vocalBins = Math.max(1, Math.floor(freqData.length * 0.5));
          let sum = 0;
          for (let i = 0; i < vocalBins; i++) sum += freqData[i];
          energy = sum / (vocalBins * 255.0);
        }} else if (visualState === "SPEAKING" && audioEl && !audioEl.paused) {{
          // Safe fallback if Web Audio analyser is unavailable in a restricted browser
          energy = 0.25 + 0.15 * Math.abs(Math.sin(phaseTick * 2.2));
        }}

        // Drive AI Avatar mouth & halo
        if (mouthEl) {{
          if (visualState === "SPEAKING") {{
            const ry = (1.6 + Math.min(7.5, energy * 14.0)).toFixed(2);
            mouthEl.setAttribute("ry", ry);
          }} else if (visualState === "THINKING" || visualState === "AI_THINKING") {{
            mouthEl.setAttribute("ry", "1.2");
          }} else {{
            mouthEl.setAttribute("ry", "1.5");
          }}
        }}
        if (headEl) {{
          if (visualState === "LISTENING") {{
            const tilt = (Math.sin(phaseTick * 0.5) * 1.8).toFixed(2);
            headEl.style.transform = "rotate(" + tilt + "deg)";
          }} else if (visualState === "SPEAKING") {{
            const bob = (Math.sin(phaseTick * 1.2) * (1.0 + energy * 2.0)).toFixed(2);
            headEl.style.transform = "translateY(" + bob + "px)";
          }} else {{
            headEl.style.transform = "none";
          }}
        }}
        if (halo) {{
          if (visualState === "SPEAKING") {{
            const spread = Math.round(4 + energy * 14);
            halo.style.boxShadow = "0 0 " + (spread * 2) + "px " + spread + "px rgba(59,130,246,0.65)";
          }} else if (visualState === "LISTENING") {{
            halo.style.boxShadow = "0 0 12px 4px rgba(16,185,129,0.5)";
          }} else if (visualState === "THINKING" || visualState === "AI_THINKING") {{
            const pulse = Math.round(3 + 4 * Math.abs(Math.sin(phaseTick)));
            halo.style.boxShadow = "0 0 14px " + pulse + "px rgba(245,158,11,0.55)";
          }} else if (visualState === "DISCONNECTED" || visualState === "ERROR") {{
            halo.style.boxShadow = "0 0 8px 3px rgba(239,68,68,0.55)";
          }} else {{
            halo.style.boxShadow = "0 0 0 3px rgba(59,130,246,0.35)";
          }}
        }}

        // Drive Voice Visualizer bars
        if (vizCtx && vizCanvas) {{
          const w = vizCanvas.width;
          const h = vizCanvas.height;
          vizCtx.fillStyle = "#020617";
          vizCtx.fillRect(0, 0, w, h);
          const bars = 24;
          const gap = 4;
          const barW = (w - gap * (bars + 1)) / bars;
          for (let i = 0; i < bars; i++) {{
            let amp = 0.06;
            if (freqData && freqData.length > 0) {{
              const idx = Math.min(freqData.length - 1, Math.floor((i / bars) * freqData.length));
              amp = Math.max(0.06, freqData[idx] / 255.0);
            }} else if (visualState === "THINKING" || visualState === "AI_THINKING") {{
              amp = 0.12 + 0.1 * Math.abs(Math.sin(phaseTick + i * 0.35));
            }} else if (visualState === "SPEAKING") {{
              amp = 0.2 + 0.35 * Math.abs(Math.sin(phaseTick * 1.8 + i * 0.5));
            }}
            const bh = Math.max(4, Math.round(amp * (h - 18)));
            const x = gap + i * (barW + gap);
            const y = Math.round((h - bh) / 2);
            vizCtx.fillStyle =
              visualState === "LISTENING" ? "#10b981" :
              (visualState === "THINKING" || visualState === "AI_THINKING") ? "#f59e0b" :
              (visualState === "DISCONNECTED" || visualState === "ERROR") ? "#ef4444" : "#3b82f6";
            vizCtx.fillRect(x, y, barW, bh);
          }}
        }}

        rafId = requestAnimationFrame(renderFrame);
      }}

      blinkTimer = setInterval(() => {{
        if (!eyeL || !eyeR) return;
        eyeL.setAttribute("ry", "0.4");
        eyeR.setAttribute("ry", "0.4");
        setTimeout(() => {{
          if (eyeL) eyeL.setAttribute("ry", "2.8");
          if (eyeR) eyeR.setAttribute("ry", "2.8");
        }}, 130);
      }}, 4200);

      if (audioEl) {{
        audioEl.addEventListener("play", () => {{
          ensureTtsAnalyser();
          setVisualState("SPEAKING");
        }});
        audioEl.addEventListener("pause", () => {{
          if (audioEl.currentTime > 0 && !audioEl.ended) {{
            setVisualState("PAUSED");
          }} else {{
            setVisualState("IDLE");
          }}
        }});
        audioEl.addEventListener("ended", () => setVisualState("IDLE"));
        audioEl.addEventListener("error", () => setVisualState("IDLE"));
      }}

      rafId = requestAnimationFrame(renderFrame);

      function cleanup() {{
        if (rafId) cancelAnimationFrame(rafId);
        if (blinkTimer) clearInterval(blinkTimer);
        if (micSource) {{ try {{ micSource.disconnect(); }} catch (e) {{}} }}
        if (audioCtx) audioCtx.close().catch(() => {{}});
      }}

      window.MockSarthiVisuals = {{
        setVisualState,
        setVisualMode,
        attachMicStream,
        cleanup,
      }};
    }})();
    """
