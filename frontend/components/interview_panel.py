"""Minimal Streamlit component for Shared AI Interview Sessions (Phase 5)."""

from typing import Any, Optional

import httpx
import streamlit as st

from frontend.components.question_panel import fetch_question_sets


def _api_post(url: str, payload: Optional[dict[str, Any]] = None, timeout: float = 60.0) -> tuple[bool, Any]:
    try:
        resp = httpx.post(url, json=payload, timeout=timeout)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            return False, f"Error ({resp.status_code}): {detail}"
        return True, resp.json()
    except Exception as exc:
        return False, str(exc)


def _api_get(url: str, timeout: float = 10.0) -> tuple[bool, Any]:
    try:
        resp = httpx.get(url, timeout=timeout)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            return False, f"Error ({resp.status_code}): {detail}"
        return True, resp.json()
    except Exception as exc:
        return False, str(exc)


def render_interview_panel(backend_url: str) -> None:
    """Render the Shared AI Interview Session interface."""
    st.divider()
    st.subheader("AI Interview Session (Phase 5)")
    base = f"{backend_url.rstrip('/')}/api/v1/interviews"

    if "mocksarthi_session_id" not in st.session_state:
        st.session_state["mocksarthi_session_id"] = "streamlit-local-session"

    ok_sets, sets_or_err = fetch_question_sets(backend_url)
    completed_sets = [
        s for s in (sets_or_err if ok_sets and isinstance(sets_or_err, list) else [])
        if s.get("generation_status") == "completed" and s.get("generated_question_count", 0) > 0
    ]

    if not completed_sets:
        st.info("Generate a question set in Phase 4 above to start an AI Interview Session.")
        return

    set_options = {
        f"{s['target_role']} | {s['category']} ({s['difficulty']}, {s['generated_question_count']}q) [{s['id'][:8]}]": s["id"]
        for s in completed_sets
    }
    selected_set_label = st.selectbox(
        "Select Generated Question Set",
        list(set_options.keys()),
        key="iv_qset_select",
    )
    comm_mode = st.selectbox(
        "Communication Mode",
        ["text", "voice", "video"],
        index=0,
        help="Text mode is active now; voice and video modes share this same engine in later phases.",
        key="iv_comm_mode",
    )

    if st.button("Create & Start Interview Session"):
        ok_create, created = _api_post(
            f"{base}/sessions",
            payload={
                "question_set_id": set_options[selected_set_label],
                "communication_mode": comm_mode,
                "candidate_session_id": st.session_state["mocksarthi_session_id"],
            },
        )
        if not ok_create:
            st.error(str(created))
        else:
            with st.spinner("Starting AI Interviewer..."):
                ok_start, turn = _api_post(f"{base}/sessions/{created['id']}/start")
            if ok_start:
                st.session_state["active_interview_id"] = created["id"]
                st.session_state["active_interview_turn"] = turn
                st.rerun()
            else:
                st.error(str(turn))

    active_id: Optional[str] = st.session_state.get("active_interview_id")
    if active_id:
        ok_sess, sess = _api_get(f"{base}/sessions/{active_id}")
        ok_prog, prog = _api_get(f"{base}/sessions/{active_id}/progress")
        if ok_sess and ok_prog:
            st.markdown(
                f"#### Session `{sess['id'][:8]}` — **{sess['target_role']}** "
                f"(`{sess['status']}` | Mode: `{sess['communication_mode']}`)"
            )
            st.write(
                f"Progress: **{prog['answered_questions']} / {prog['total_questions']}** "
                f"answered ({prog['completion_percentage']}%) | Duration: {prog['duration_minutes']} min"
            )

            col1, col2, col3 = st.columns(3)
            with col1:
                if sess["status"] == "IN_PROGRESS" and st.button("Pause Interview"):
                    ok_p, res_p = _api_post(f"{base}/sessions/{active_id}/pause")
                    if ok_p:
                        st.rerun()
                    else:
                        st.error(str(res_p))
                elif sess["status"] == "PAUSED" and st.button("Resume Interview"):
                    ok_r, res_r = _api_post(f"{base}/sessions/{active_id}/resume")
                    if ok_r:
                        st.rerun()
                    else:
                        st.error(str(res_r))
            with col2:
                if sess["status"] in {"CREATED", "IN_PROGRESS", "PAUSED"} and st.button("End Interview"):
                    ok_e, res_e = _api_post(f"{base}/sessions/{active_id}/end", payload={"cancel": False})
                    if ok_e:
                        st.rerun()
                    else:
                        st.error(str(res_e))

            if sess["status"] == "IN_PROGRESS":
                ok_q, active_q = _api_get(f"{base}/sessions/{active_id}/current-question")
                if ok_q and isinstance(active_q, dict):
                    st.markdown(
                        f"**Active Question {active_q['order_index']} "
                        f"({active_q['category']} / {active_q['subcategory']}):**"
                    )
                    st.write(active_q["question_text"])

                    answer_text = st.text_area(
                        "Your Answer",
                        height=140,
                        key=f"iv_answer_{active_q['id']}",
                    )
                    if st.button("Submit Answer"):
                        with st.spinner("Sending answer to AI Interviewer..."):
                            ok_ans, turn_res = _api_post(
                                f"{base}/sessions/{active_id}/answer",
                                payload={
                                    "question_id": active_q["id"],
                                    "answer_text": answer_text,
                                    "input_source": sess["communication_mode"],
                                },
                            )
                        if ok_ans:
                            st.session_state["active_interview_turn"] = turn_res
                            st.rerun()
                        else:
                            st.error(str(turn_res))

            ok_hist, history = _api_get(f"{base}/sessions/{active_id}/history")
            if ok_hist and isinstance(history, list) and history:
                st.markdown("#### Conversation History")
                for msg in history:
                    speaker = "Interviewer" if msg["role"] == "interviewer" else "Candidate"
                    st.write(f"**Turn {msg['turn_number']} ({speaker}):** {msg['content']}")
