"""Tests for Phase 12: AI Avatar & Real-Time Voice Visualizer."""

import streamlit.components.v1 as components

from frontend.components.ai_visual_engine import (
    get_ai_visual_engine_js,
    get_ai_visual_panel_html,
)
from frontend.components.video_interview_component import render_video_interview_console
from frontend.components.voice_capture_component import render_voice_console


def test_ai_visual_panel_html_supports_avatar_and_visualizer_modes() -> None:
    """Verify both AI Avatar and Voice Visualizer views, controls, and privacy notice render cleanly."""
    avatar_html = get_ai_visual_panel_html(initial_mode="avatar", panel_height=240)
    assert "ms-avatar-view" in avatar_html
    assert "ms-avatar-svg" in avatar_html
    assert "ms-avatar-mouth" in avatar_html
    assert "ms-ai-viz-canvas" in avatar_html
    assert "btn-mode-avatar" in avatar_html
    assert "btn-mode-visualizer" in avatar_html
    assert "no facial recognition" in avatar_html.lower()

    viz_html = get_ai_visual_panel_html(initial_mode="visualizer", panel_height=220)
    assert 'id="ms-visualizer-view" style="display:flex;' in viz_html
    assert 'id="ms-avatar-view" style="display:none;' in viz_html


def test_ai_visual_engine_js_states_audio_sync_and_cleanup() -> None:
    """Verify JS controller wires AudioContext AnalyserNode, all interview states, and cleanup."""
    js = get_ai_visual_engine_js(
        audio_element_id="v-audio-player",
        session_id="sess-123",
        default_mode="avatar",
    )
    for required in [
        "createMediaElementSource",
        "createAnalyser",
        "getByteFrequencyData",
        "setVisualMode",
        "setVisualState",
        "attachMicStream",
        "cleanup",
        "SPEAKING",
        "LISTENING",
        "THINKING",
        "PAUSED",
        "DISCONNECTED",
        "ms_visual_mode_",
    ]:
        assert required in js


def test_voice_and_video_consoles_embed_phase12_visual_engine(monkeypatch) -> None:
    """Verify both Voice (Phase 10) and Video (Phase 11) components embed Phase 12 visual engine."""
    captured: list[str] = []
    monkeypatch.setattr(components, "html", lambda html, height=None: captured.append(html))

    render_voice_console(
        backend_url="http://127.0.0.1:8000",
        session_id="sess-v1",
        question_id="q-1",
        candidate_session_id="cand-1",
        visual_mode="visualizer",
    )
    render_video_interview_console(
        backend_url="http://127.0.0.1:8000",
        session_id="sess-vid1",
        question_id="q-1",
        candidate_session_id="cand-1",
        visual_mode="avatar",
    )

    assert len(captured) == 2
    # Voice console uses ms-audio-player + visualizer default
    assert "ms-audio-player" in captured[0]
    assert "MockSarthiVisuals" in captured[0]
    # Video console preserves candidate webcam + uses v-audio-player + avatar default
    assert "v-local-video" in captured[1]
    assert "v-audio-player" in captured[1]
    assert "MockSarthiVisuals" in captured[1]


def test_ai_visual_engine_js_executes_cleanly_in_nodejs_runtime() -> None:
    """Verify generated JS passes Node syntax check and executes mode/state/cleanup transitions."""
    import shutil
    import subprocess

    node_bin = shutil.which("node")
    if not node_bin:
        return

    js = get_ai_visual_engine_js(
        audio_element_id="v-audio-player",
        session_id="node-test",
        default_mode="avatar",
    )

    harness = """
    const listeners = {};
    const makeEl = (id) => ({
      id,
      style: {},
      textContent: "",
      listeners: {},
      attrs: {},
      paused: true,
      currentTime: 0,
      ended: false,
      setAttribute(k, v) { this.attrs[k] = v; },
      addEventListener(ev, fn) { this.listeners[ev] = fn; listeners[id + ":" + ev] = fn; },
      getContext() { return { fillStyle: "", fillRect() {} }; },
      width: 360,
      height: 110,
    });
    const elems = {};
    global.document = {
      getElementById(id) { if (!elems[id]) elems[id] = makeEl(id); return elems[id]; }
    };
    global.window = {
      localStorage: { _d: {}, getItem(k) { return this._d[k] || null; }, setItem(k, v) { this._d[k] = v; } },
      addEventListener() {},
    };
    global.requestAnimationFrame = () => 1;
    global.cancelAnimationFrame = () => {};
    """ + js + """
    window.MockSarthiVisuals.setVisualMode("visualizer");
    if (elems["ms-visualizer-view"].style.display !== "flex") throw new Error("visualizer mode failed");
    window.MockSarthiVisuals.setVisualMode("avatar");
    if (elems["ms-avatar-view"].style.display !== "flex") throw new Error("avatar mode failed");
    listeners["v-audio-player:play"]();
    if (elems["ms-visual-state-pill"].textContent !== "SPEAKING") throw new Error("SPEAKING state failed");
    listeners["v-audio-player:ended"]();
    if (elems["ms-visual-state-pill"].textContent !== "IDLE") throw new Error("IDLE state failed");
    window.MockSarthiVisuals.cleanup();
    console.log("NODE_VISUAL_ENGINE_OK");
    """

    proc = subprocess.run(
        [node_bin, "-e", harness],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert "NODE_VISUAL_ENGINE_OK" in proc.stdout
