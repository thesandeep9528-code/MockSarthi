"""Streamlit Text & Voice Interview Mode, Final Report, and History (Phases 9–10)."""

import base64
from typing import Any, Optional

import httpx
import streamlit as st
import streamlit.components.v1 as components

from frontend.components.jd_panel import fetch_jd_list
from frontend.components.question_panel import (
    DIFFICULTY_LEVELS,
    INTERVIEW_CATEGORIES,
    fetch_question_sets,
    generate_questions_from_backend,
)
from frontend.components.recording_component import (
    render_media_player_with_transcript_seek,
    render_recording_controls_widget,
)
from frontend.components.resume_panel import fetch_resume_list
from frontend.components.video_interview_component import render_video_interview_console
from frontend.components.voice_capture_component import render_voice_console


def _api_post(
    url: str,
    payload: Optional[dict[str, Any]] = None,
    timeout: float = 90.0,
) -> tuple[bool, Any]:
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


def _api_get(
    url: str,
    params: Optional[dict[str, Any]] = None,
    timeout: float = 15.0,
) -> tuple[bool, Any]:
    try:
        resp = httpx.get(url, params=params, timeout=timeout)
        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            return False, f"Error ({resp.status_code}): {detail}"
        return True, resp.json()
    except Exception as exc:
        return False, str(exc)


def _fmt_mmss(seconds: int) -> str:
    mins, secs = divmod(max(0, int(seconds)), 60)
    return f"{mins:02d}:{secs:02d}"


def _render_evaluation_card(eval_data: dict[str, Any], eval_base: str, session_id: str) -> None:
    """Render concise, candidate-safe evaluation feedback (never exposes hidden criteria)."""
    status = eval_data.get("evaluation_status")
    answer_id = eval_data.get("answer_id")

    if status == "failed":
        st.error(f"Evaluation failed: {eval_data.get('error_message', 'Unknown error')}")
        if answer_id and st.button("Retry Evaluation", key=f"retry_eval_{answer_id}"):
            ok_retry, retry_res = _api_post(
                f"{eval_base}/answers/{answer_id}/retry?session_id={session_id}"
            )
            if ok_retry:
                st.rerun()
            else:
                st.error(str(retry_res))
        return

    if status != "completed":
        st.info(f"Evaluation status: {status}")
        return

    st.markdown(
        f"**Overall Score:** {eval_data.get('overall_score', 0):.1f} / 100 "
        f"(Confidence: `{eval_data.get('evaluation_confidence', 'N/A')}`)"
    )

    dims = eval_data.get("dimension_scores") or {}
    if dims:
        st.write(
            f"Technical Accuracy: **{dims.get('technical_accuracy', 0):.0f}** | "
            f"Conceptual Understanding: **{dims.get('conceptual_understanding', 0):.0f}** | "
            f"Reasoning: **{dims.get('problem_solving_and_reasoning', 0):.0f}** | "
            f"Completeness: **{dims.get('completeness', 0):.0f}** | "
            f"Clarity: **{dims.get('communication_clarity', 0):.0f}**"
        )

    fb = eval_data.get("feedback") or {}
    if fb.get("summary"):
        st.write(fb["summary"])
    if fb.get("strengths"):
        st.write("**Strengths:**")
        for s in fb["strengths"]:
            st.write(f"- {s}")
    if fb.get("incorrect_statements"):
        st.write("**Mistakes / Incorrect Statements:**")
        for m in fb["incorrect_statements"]:
            st.write(f"- {m}")
    if fb.get("missing_concepts"):
        st.write("**Missing Concepts:**")
        for mc in fb["missing_concepts"]:
            st.write(f"- {mc}")
    if fb.get("improvement_suggestions"):
        st.write("**Improvement Suggestions:**")
        for imp in fb["improvement_suggestions"]:
            st.write(f"- {imp}")

    coding = fb.get("coding_details")
    if coding:
        st.write(
            f"**Coding Review:** Logic: {coding.get('logic_correctness')} | "
            f"Edge Cases: {coding.get('edge_case_handling')} | "
            f"Time: `{coding.get('time_complexity')}` | Space: `{coding.get('space_complexity')}`"
        )
        if coding.get("corrected_or_improved_solution"):
            st.code(coding["corrected_or_improved_solution"])

    star = fb.get("behavioral_star")
    if star:
        st.write(
            f"**STAR Check:** S: {star.get('situation') or 'Missing'} | "
            f"T: {star.get('task') or 'Missing'} | "
            f"A: {star.get('action') or 'Missing'} | "
            f"R: {star.get('result') or 'Missing'}"
        )

    if fb.get("ideal_answer"):
        with st.expander("View Ideal Answer"):
            st.write(fb["ideal_answer"])


def _render_final_report(base: str, session_id: str, candidate_session_id: str) -> None:
    """Fetch and display the Phase 9 Final Interview Report."""
    ok_rep, rep = _api_get(
        f"{base}/sessions/{session_id}/report",
        params={"candidate_session_id": candidate_session_id},
    )
    if not ok_rep or not isinstance(rep, dict):
        st.warning(f"Report unavailable: {rep}")
        return

    st.markdown("### Final Interview Performance Report")
    overall = rep.get("overall_score")
    score_label = f"{overall:.1f} / 100" if overall is not None else "Insufficient evaluation data"

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Overall Score", score_label)
    c2.metric("Original Questions", f"{rep.get('answered_original_questions', 0)}/{rep.get('total_original_questions', 0)}")
    c3.metric("Follow-Ups Asked", str(rep.get("total_followup_questions", 0)))
    c4.metric("Evaluated Answers", str(rep.get("evaluated_answers_count", 0)))

    if not rep.get("has_sufficient_evaluations"):
        st.info("Not enough completed evaluations were recorded to compute a reliable overall score.")

    dims = rep.get("dimension_averages") or {}
    if dims:
        st.markdown("**Dimension Averages (0–100):**")
        st.write(
            f"Technical Accuracy: **{dims.get('technical_accuracy', 'N/A')}** | "
            f"Conceptual Understanding: **{dims.get('conceptual_understanding', 'N/A')}** | "
            f"Problem-Solving: **{dims.get('problem_solving_and_reasoning', 'N/A')}** | "
            f"Completeness: **{dims.get('completeness', 'N/A')}** | "
            f"Communication Clarity: **{dims.get('communication_clarity', 'N/A')}**"
        )

    cat_perf = rep.get("category_performance") or []
    if cat_perf:
        st.markdown("**Category-Wise Performance:**")
        for cp in cat_perf:
            avg_txt = f"{cp['average_score']:.1f}/100" if cp.get("average_score") is not None else "N/A"
            st.write(
                f"- **{cp['category']}**: {avg_txt} "
                f"({cp.get('evaluated_count', 0)}/{cp.get('question_count', 0)} evaluated)"
            )

    for label, key in [
        ("Strongest Areas", "strongest_areas"),
        ("Weakest Areas", "weakest_areas"),
        ("Common Mistakes", "common_mistakes"),
        ("Missing Concepts", "missing_concepts"),
        ("Improvement Recommendations", "improvement_recommendations"),
        ("Suggested Next Preparation Steps", "next_preparation_steps"),
    ]:
        items = rep.get(key) or []
        if items:
            st.markdown(f"**{label}:**")
            for item in items:
                st.write(f"- {item}")

    q_items = rep.get("question_reviews") or []
    if q_items:
        st.markdown("**Question-by-Question Review:**")
        for qi in q_items:
            q_score = f"{qi['overall_score']:.1f}/100" if qi.get("overall_score") is not None else "Not evaluated"
            with st.expander(f"Q{qi['order_index']} [{qi['category']} | {qi['difficulty']}] — {q_score}"):
                st.write(f"**Question:** {qi['question_text']}")
                st.write(f"**Your Answer:** {qi.get('answer_text') or '(Not answered)'}")
                if qi.get("summary"):
                    st.write(f"**Summary:** {qi['summary']}")
                if qi.get("strengths"):
                    st.write("**Strengths:** " + "; ".join(qi["strengths"]))
                if qi.get("incorrect_statements"):
                    st.write("**Mistakes:** " + "; ".join(qi["incorrect_statements"]))
                if qi.get("missing_concepts"):
                    st.write("**Missing Concepts:** " + "; ".join(qi["missing_concepts"]))
                if qi.get("improvement_suggestions"):
                    st.write("**Improvements:** " + "; ".join(qi["improvement_suggestions"]))
                if qi.get("ideal_answer"):
                    st.write(f"**Ideal Answer:** {qi['ideal_answer']}")

    st.caption(
        "Note: MockSarthi scores reflect rubric-based practice evaluations and do not guarantee real interview outcomes."
    )


def _render_setup_section(backend_url: str, base: str, candidate_session_id: str) -> None:
    """Render Text Interview Setup (new configuration or existing question set)."""
    tab_new, tab_existing = st.tabs(["Configure New Text Interview", "Use Existing Question Set"])

    with tab_new:
        ok_res, resumes = fetch_resume_list(backend_url)
        ready_resumes = [
            r for r in (resumes if ok_res and isinstance(resumes, list) else [])
            if r.get("processing_status") == "completed"
        ]
        if not ready_resumes:
            st.info("Upload and analyze a PDF resume above before starting a personalized interview.")
        else:
            res_map = {
                f"{r.get('original_filename', 'Resume')} [{r['id'][:8]}]": r["id"]
                for r in ready_resumes
            }
            sel_res_label = st.selectbox("Saved Resume", list(res_map.keys()), key="p9_res_select")

            ok_jds, jds = fetch_jd_list(backend_url)
            ready_jds = [
                j for j in (jds if ok_jds and isinstance(jds, list) else [])
                if j.get("analysis_status") == "completed"
            ]
            jd_map: dict[str, Optional[str]] = {"None (Resume-Only Interview)": None}
            for j in ready_jds:
                jd_map[f"{j.get('company_name', '')} — {j.get('job_title', '')} [{j['id'][:8]}]"] = j["id"]
            sel_jd_label = st.selectbox("Saved Job Description (Optional)", list(jd_map.keys()), key="p9_jd_select")

            col_a, col_b = st.columns(2)
            with col_a:
                target_role = st.text_input("Target Role", value="Python Developer", key="p9_role")
                target_level = st.selectbox(
                    "Target Level",
                    options=["Internship", "Entry-level/Fresher", "Junior-level"],
                    index=0,
                    key="p15_target_level",
                )
                sim_type = st.selectbox(
                    "Simulation Type",
                    options=[
                        "Technical Interview",
                        "Coding and Problem-Solving Interview",
                        "Project Deep-Dive Interview",
                        "HR and Behavioral Interview",
                        "Mixed Technical + HR Interview",
                    ],
                    index=4,
                    key="p15_sim_type",
                )
                category = st.selectbox("Interview Category", INTERVIEW_CATEGORIES, index=7, key="p9_cat")
            with col_b:
                difficulty = st.selectbox("Difficulty", DIFFICULTY_LEVELS, index=3, key="p9_diff")
                num_questions = st.number_input("Number of Questions", min_value=1, max_value=10, value=4, key="p9_numq")
                duration_minutes = st.number_input("Duration (minutes)", min_value=5, max_value=90, value=20, key="p9_dur")
                feedback_mode = st.radio(
                    "Feedback Visibility",
                    options=["simulation", "practice"],
                    format_func=lambda x: (
                        "Interview Simulation (Report at End)"
                        if x == "simulation"
                        else "Practice Mode (Feedback After Each Answer)"
                    ),
                    key="p9_fb_mode",
                )
            st.session_state["p15_selected_level"] = target_level
            st.session_state["p15_selected_sim_type"] = sim_type
            enable_followups = st.checkbox("Enable Contextual Follow-Up Questions", value=True, key="p9_followups")
            comm_mode_new = st.radio(
                "Interview Mode",
                options=["text", "voice", "video"],
                format_func=lambda x: (
                    "Text Interview"
                    if x == "text"
                    else ("Voice Interview (Mic + AI Speech)" if x == "voice" else "Video Interview (Webcam + Mic + AI)")
                ),
                horizontal=True,
                key="p10_comm_mode_new",
            )

            if st.button("Generate & Start Interview", key="p9_start_new"):
                if not target_role.strip():
                    st.error("Please enter a target role.")
                else:
                    with st.spinner("Generating personalized questions..."):
                        ok_q, q_res = generate_questions_from_backend(
                            backend_url,
                            payload={
                                "resume_id": res_map[sel_res_label],
                                "jd_analysis_id": jd_map[sel_jd_label],
                                "target_role": target_role.strip(),
                                "category": category,
                                "difficulty": difficulty,
                                "question_count": int(num_questions),
                                "duration_minutes": int(duration_minutes),
                                "session_id": candidate_session_id,
                            },
                        )
                    if not ok_q or not isinstance(q_res, dict):
                        st.error(str(q_res))
                    else:
                        ok_c, created = _api_post(
                            f"{base}/sessions",
                            payload={
                                "question_set_id": q_res["id"],
                                "communication_mode": comm_mode_new,
                                "feedback_mode": feedback_mode,
                                "enable_followups": enable_followups,
                                "candidate_session_id": candidate_session_id,
                            },
                        )
                        if not ok_c:
                            st.error(str(created))
                        else:
                            with st.spinner("Starting AI Interviewer..."):
                                ok_s, turn = _api_post(f"{base}/sessions/{created['id']}/start")
                            if ok_s:
                                st.session_state["active_interview_id"] = created["id"]
                                st.session_state["active_interview_turn"] = turn
                                if comm_mode_new in {"voice", "video"}:
                                    ok_tts, tts_res = _api_post(
                                        f"{backend_url.rstrip('/')}/api/v1/voice/sessions/{created['id']}/tts",
                                        payload={"candidate_session_id": candidate_session_id},
                                    )
                                    if ok_tts and isinstance(tts_res, dict) and tts_res.get("tts_audio_base64"):
                                        st.session_state["p10_latest_tts_b64"] = tts_res["tts_audio_base64"]
                                st.rerun()
                            else:
                                st.error(str(turn))

    with tab_existing:
        ok_sets, sets_or_err = fetch_question_sets(backend_url)
        completed_sets = [
            s for s in (sets_or_err if ok_sets and isinstance(sets_or_err, list) else [])
            if s.get("generation_status") == "completed" and s.get("generated_question_count", 0) > 0
        ]
        if not completed_sets:
            st.info("No saved question sets available yet.")
        else:
            set_options = {
                f"{s['target_role']} | {s['category']} ({s['difficulty']}, {s['generated_question_count']}q) [{s['id'][:8]}]": s["id"]
                for s in completed_sets
            }
            selected_set_label = st.selectbox("Select Saved Question Set", list(set_options.keys()), key="iv_qset_select")
            fb_existing = st.radio(
                "Feedback Visibility",
                options=["simulation", "practice"],
                format_func=lambda x: "Simulation (Final Report Only)" if x == "simulation" else "Practice (After Each Answer)",
                key="iv_fb_existing",
            )
            fu_existing = st.checkbox("Enable Contextual Follow-Ups", value=True, key="iv_fu_existing")
            comm_existing = st.radio(
                "Interview Mode",
                options=["text", "voice", "video"],
                format_func=lambda x: (
                    "Text Interview"
                    if x == "text"
                    else ("Voice Interview (Mic + AI Speech)" if x == "voice" else "Video Interview (Webcam + Mic + AI)")
                ),
                horizontal=True,
                key="p10_comm_existing",
            )

            if st.button("Start Interview from Question Set", key="iv_start_existing"):
                ok_create, created = _api_post(
                    f"{base}/sessions",
                    payload={
                        "question_set_id": set_options[selected_set_label],
                        "communication_mode": comm_existing,
                        "feedback_mode": fb_existing,
                        "enable_followups": fu_existing,
                        "candidate_session_id": candidate_session_id,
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
                        if comm_existing in {"voice", "video"}:
                            ok_tts, tts_res = _api_post(
                                f"{backend_url.rstrip('/')}/api/v1/voice/sessions/{created['id']}/tts",
                                payload={"candidate_session_id": candidate_session_id},
                            )
                            if ok_tts and isinstance(tts_res, dict) and tts_res.get("tts_audio_base64"):
                                st.session_state["p10_latest_tts_b64"] = tts_res["tts_audio_base64"]
                        st.rerun()
                    else:
                        st.error(str(turn))


def _render_history_and_comparison(base: str, candidate_session_id: str) -> None:
    """Render Interview History and multi-session Comparison."""
    st.markdown("### Interview History & Comparison")
    ok_list, sessions = _api_get(
        f"{base}/sessions",
        params={"candidate_session_id": candidate_session_id, "limit": 25},
    )
    if not ok_list or not isinstance(sessions, list) or not sessions:
        st.caption("No previous interview sessions recorded yet.")
        return

    for s in sessions:
        score_txt = f"{s['overall_score']:.1f}/100" if s.get("overall_score") is not None else "N/A"
        created_str = str(s.get("created_at", ""))[:19].replace("T", " ")
        rec_base = base.replace("/api/v1/interviews", "/api/v1/recordings")
        ok_sum, sum_data = _api_get(
            f"{rec_base}/sessions/{s['id']}/summary",
            params={"candidate_session_id": candidate_session_id},
        )
        avail_txt = ""
        if ok_sum and isinstance(sum_data, dict):
            avail_txt = (
                f" | Rec: {'Yes' if sum_data.get('recording_available') else 'No'}"
                f" | Transcript: {'Yes' if sum_data.get('transcript_available') else 'No'}"
                f" | Report: {'Yes' if sum_data.get('evaluation_available') else 'No'}"
            )
        label = (
            f"{created_str} | {s['target_role']} ({s['category']} / {s['difficulty']}) | "
            f"{s['duration_minutes']}m | Mode: `{s['communication_mode']}` | Status: `{s['status']}` | Score: **{score_txt}**{avail_txt}"
        )
        col_l, col_r = st.columns([4, 1])
        col_l.write(label)
        if col_r.button("Open", key=f"open_hist_{s['id']}"):
            st.session_state["active_interview_id"] = s["id"]
            st.session_state.pop("active_interview_turn", None)
            st.rerun()

    completed_sessions = [s for s in sessions if s.get("status") == "COMPLETED"]
    if len(completed_sessions) >= 2:
        st.markdown("#### Compare Completed Interviews")
        comp_map = {
            f"{s['target_role']} | {s['category']} ({s['difficulty']}) [{s['id'][:8]}]": s["id"]
            for s in completed_sessions
        }
        chosen = st.multiselect(
            "Select 2 or more completed sessions to compare",
            options=list(comp_map.keys()),
            key="p9_compare_select",
        )
        if len(chosen) >= 2 and st.button("Compare Selected Interviews", key="p9_compare_btn"):
            ids = [comp_map[c] for c in chosen]
            ok_cmp, cmp_data = _api_get(
                f"{base}/sessions/compare",
                params={"session_ids": ids, "candidate_session_id": candidate_session_id},
            )
            if ok_cmp and isinstance(cmp_data, dict):
                for item in cmp_data.get("sessions", []):
                    sc = f"{item['overall_score']:.1f}/100" if item.get("overall_score") is not None else "N/A"
                    st.write(
                        f"- **{item['target_role']}** (`{item['category']}` / `{item['difficulty']}`): "
                        f"Score **{sc}** | Answered {item['answered_questions']}/{item['total_questions']} | "
                        f"Time {_fmt_mmss(item['elapsed_seconds'])}"
                    )
            else:
                st.error(str(cmp_data))


def render_interview_panel(backend_url: str) -> None:
    """Render Phase 9–12 Text, Voice & Video Interview Mode with AI Avatar & Visualizer."""
    st.divider()
    st.subheader("AI Interview Mode — Text, Voice & Video (Phases 9–12)")
    base = f"{backend_url.rstrip('/')}/api/v1/interviews"
    voice_base = f"{backend_url.rstrip('/')}/api/v1/voice"
    video_base = f"{backend_url.rstrip('/')}/api/v1/video"
    eval_base = f"{backend_url.rstrip('/')}/api/v1/evaluations"
    adaptive_base = f"{backend_url.rstrip('/')}/api/v1/adaptive"

    if "mocksarthi_session_id" not in st.session_state:
        st.session_state["mocksarthi_session_id"] = "streamlit-local-session"
    candidate_session_id: str = st.session_state["mocksarthi_session_id"]

    _render_setup_section(backend_url, base, candidate_session_id)

    active_id: Optional[str] = st.session_state.get("active_interview_id")
    if active_id:
        ok_sess, sess = _api_get(
            f"{base}/sessions/{active_id}",
            params={"candidate_session_id": candidate_session_id},
        )
        ok_prog, prog = _api_get(
            f"{base}/sessions/{active_id}/progress",
            params={"candidate_session_id": candidate_session_id},
        )
        if ok_sess and ok_prog:
            st.divider()
            fb_mode = sess.get("feedback_mode", "simulation")
            st.markdown(
                f"### Interview Session `{sess['id'][:8]}` — **{sess['target_role']}** "
                f"(`{sess['status']}` | `{sess['category']}` | `{sess['difficulty']}` | "
                f"Feedback: `{fb_mode}`)"
            )

            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Questions", f"{prog['answered_questions']} / {prog['total_questions']}")
            m2.metric("Follow-Ups", str(prog.get("total_followups_asked", 0)))
            m3.metric("Elapsed", _fmt_mmss(prog.get("elapsed_seconds", 0)))
            m4.metric("Remaining", _fmt_mmss(prog.get("remaining_seconds", 0)))

            if sess["status"] == "IN_PROGRESS":
                rem_init = int(prog.get("remaining_seconds", 0))
                el_init = int(prog.get("elapsed_seconds", 0))
                components.html(
                    f"""
                    <div style="font-family:monospace;font-size:13px;color:#334155;padding:2px 0;">
                      Live Clock — Elapsed: <span id="ms-el"></span> | Remaining: <span id="ms-rem"></span>
                    </div>
                    <script>
                      let el = {el_init};
                      let rem = {rem_init};
                      function fmt(s) {{
                        const m = String(Math.floor(Math.max(0, s) / 60)).padStart(2, '0');
                        const sec = String(Math.max(0, s) % 60).padStart(2, '0');
                        return m + ':' + sec;
                      }}
                      function tick() {{
                        document.getElementById('ms-el').textContent = fmt(el);
                        document.getElementById('ms-rem').textContent = fmt(rem);
                        el += 1;
                        if (rem > 0) rem -= 1;
                      }}
                      tick();
                      setInterval(tick, 1000);
                    </script>
                    """,
                    height=28,
                )

            st.progress(min(1.0, float(prog.get("completion_percentage", 0.0)) / 100.0))

            if prog.get("is_time_expired") and sess["status"] in {"IN_PROGRESS", "PAUSED"}:
                st.warning("Configured interview duration has expired. Please end the interview to view your report.")

            if sess.get("difficulty") == "Adaptive":
                ok_ad, ad_status = _api_get(f"{adaptive_base}/sessions/{active_id}")
                if ok_ad and isinstance(ad_status, dict) and ad_status.get("adaptive_enabled"):
                    st.info(f"Adaptive Difficulty — Current Level: **{ad_status.get('current_difficulty')}**")

            b1, b2, b3 = st.columns(3)
            with b1:
                if sess["status"] == "IN_PROGRESS" and st.button("Pause Interview", key="p9_pause"):
                    ok_p, res_p = _api_post(f"{base}/sessions/{active_id}/pause")
                    if ok_p:
                        st.rerun()
                    else:
                        st.error(str(res_p))
                elif sess["status"] == "PAUSED" and st.button("Resume Interview", key="p9_resume"):
                    ok_r, res_r = _api_post(f"{base}/sessions/{active_id}/resume")
                    if ok_r:
                        st.rerun()
                    else:
                        st.error(str(res_r))
            with b2:
                if sess["status"] in {"CREATED", "IN_PROGRESS", "PAUSED"} and st.button("End Interview", key="p9_end"):
                    ok_e, res_e = _api_post(f"{base}/sessions/{active_id}/end", payload={"cancel": False})
                    if ok_e:
                        st.rerun()
                    else:
                        st.error(str(res_e))
            with b3:
                if sess["status"] in {"CREATED", "IN_PROGRESS", "PAUSED"}:
                    cur_mode = sess.get("communication_mode", "text")
                    switch_target = st.selectbox(
                        "Switch Mode",
                        options=[m for m in ["text", "voice", "video"] if m != cur_mode],
                        key="p11_switch_select",
                    )
                    if st.button(f"Switch to {switch_target.title()}", key="p10_switch_mode"):
                        ok_sw, res_sw = _api_post(
                            f"{video_base}/sessions/{active_id}/mode",
                            payload={"target_mode": switch_target, "candidate_session_id": candidate_session_id},
                        )
                        if ok_sw:
                            st.rerun()
                        else:
                            st.error(str(res_sw))

            ok_hist, history = _api_get(
                f"{base}/sessions/{active_id}/history",
                params={"candidate_session_id": candidate_session_id},
            )
            if ok_hist and isinstance(history, list) and history:
                st.markdown("#### Interview Conversation")
                for msg in history:
                    role = "assistant" if msg["role"] == "interviewer" else "user"
                    with st.chat_message(role):
                        st.caption(f"Turn {msg['turn_number']} — {'AI Interviewer' if role == 'assistant' else 'You'}")
                        st.write(msg["content"])

            if sess["status"] == "IN_PROGRESS":
                ok_q, active_q = _api_get(f"{base}/sessions/{active_id}/current-question")
                if ok_q and isinstance(active_q, dict):
                    q_type = active_q.get("question_type", "")
                    if q_type.startswith("Follow-Up"):
                        st.info(
                            f"**Follow-Up Question** (on Q{active_q['order_index']} — "
                            f"{active_q['category']} / {active_q['subcategory']} | {active_q['difficulty']})"
                        )
                    else:
                        st.info(
                            f"**Original Question {active_q['order_index']}** "
                            f"({active_q['category']} / {active_q['subcategory']} | {active_q['difficulty']})"
                        )
                    st.write(active_q["question_text"])

                    coding_spec = active_q.get("coding_spec")
                    if isinstance(coding_spec, dict):
                        with st.expander("Coding Problem Specification", expanded=True):
                            st.write(f"**Problem:** {coding_spec.get('problem_statement', '')}")
                            st.write(f"**Input:** {coding_spec.get('input_format', '')}")
                            st.write(f"**Output:** {coding_spec.get('output_format', '')}")
                            st.write(f"**Constraints:** {', '.join(coding_spec.get('constraints', []))}")

                    if sess.get("communication_mode") == "video":
                        st.markdown("#### Video Interview Call (WebRTC + AI Avatar/Visualizer)")
                        visual_mode = st.radio(
                            "AI Display Mode",
                            options=["avatar", "visualizer"],
                            format_func=lambda x: "AI Avatar" if x == "avatar" else "Voice Visualizer",
                            horizontal=True,
                            key="p12_visual_mode",
                        )
                        vc1, vc2, vc3 = st.columns(3)
                        with vc1:
                            v_lang = st.selectbox(
                                "Speech Language",
                                options=["", "en", "hi"],
                                format_func=lambda x: "Auto (English / Hinglish)" if x == "" else ("English (en)" if x == "en" else "Hindi / Hinglish (hi)"),
                                key="p11_lang_pref",
                            )
                        with vc2:
                            v_consent = st.checkbox(
                                "Consent to store raw audio",
                                value=False,
                                help="Video is never recorded or stored. Audio is discarded unless you opt in.",
                                key="p11_consent_audio",
                            )
                        with vc3:
                            if st.button("Speak / Replay Question", key="p11_replay_tts"):
                                ok_tts, tts_res = _api_post(
                                    f"{voice_base}/sessions/{active_id}/tts",
                                    payload={"candidate_session_id": candidate_session_id},
                                )
                                if ok_tts and isinstance(tts_res, dict) and tts_res.get("tts_audio_base64"):
                                    st.session_state["p10_latest_tts_b64"] = tts_res["tts_audio_base64"]
                                else:
                                    st.warning(f"TTS unavailable (text shown above): {tts_res}")

                        render_video_interview_console(
                            backend_url=backend_url,
                            session_id=active_id,
                            question_id=active_q["id"],
                            candidate_session_id=candidate_session_id,
                            language=v_lang,
                            consent_retain_audio=v_consent,
                            initial_tts_base64=st.session_state.get("p10_latest_tts_b64", ""),
                            visual_mode=visual_mode,
                        )
                        if st.button("Sync Video Session", key="p11_sync_ws"):
                            st.rerun()
                    elif sess.get("communication_mode") == "voice":
                        st.markdown("#### Voice Interview Controls (AI Avatar / Visualizer)")
                        visual_mode = st.radio(
                            "AI Display Mode",
                            options=["avatar", "visualizer"],
                            format_func=lambda x: "AI Avatar" if x == "avatar" else "Voice Visualizer",
                            horizontal=True,
                            key="p12_visual_mode_voice",
                        )
                        vcol1, vcol2, vcol3 = st.columns(3)
                        with vcol1:
                            lang_pref = st.selectbox(
                                "Speech Language",
                                options=["", "en", "hi"],
                                format_func=lambda x: "Auto (English / Hinglish)" if x == "" else ("English (en)" if x == "en" else "Hindi / Hinglish (hi)"),
                                key="p10_lang_pref",
                            )
                        with vcol2:
                            consent_audio = st.checkbox(
                                "Consent to store raw audio",
                                value=False,
                                help="Off by default. Transcripts are saved; raw audio is discarded unless you opt in.",
                                key="p10_consent_audio",
                            )
                        with vcol3:
                            if st.button("Speak / Replay Question", key="p10_replay_tts"):
                                ok_tts, tts_res = _api_post(
                                    f"{voice_base}/sessions/{active_id}/tts",
                                    payload={"candidate_session_id": candidate_session_id},
                                )
                                if ok_tts and isinstance(tts_res, dict) and tts_res.get("tts_audio_base64"):
                                    st.session_state["p10_latest_tts_b64"] = tts_res["tts_audio_base64"]
                                else:
                                    st.warning(f"TTS unavailable (text shown above): {tts_res}")

                        if st.session_state.get("p10_latest_tts_b64"):
                            st.audio(
                                base64.b64decode(st.session_state["p10_latest_tts_b64"]),
                                format="audio/mp3",
                            )

                        render_voice_console(
                            backend_url=backend_url,
                            session_id=active_id,
                            question_id=active_q["id"],
                            candidate_session_id=candidate_session_id,
                            language=lang_pref,
                            consent_retain_audio=consent_audio,
                            initial_tts_base64=st.session_state.get("p10_latest_tts_b64", ""),
                            visual_mode=visual_mode,
                        )

                        if st.button("Sync Voice Session", key="p10_sync_ws"):
                            st.rerun()

                        with st.expander("Fallback: Streamlit Microphone Recorder", expanded=False):
                            audio_val = st.audio_input("Record your answer", key=f"p10_st_mic_{active_q['id']}")
                            if audio_val is not None and st.button("Transcribe Recorded Audio", key=f"p10_st_trans_{active_q['id']}"):
                                files = {"audio": (audio_val.name or "answer.wav", audio_val.getvalue(), audio_val.type or "audio/wav")}
                                data = {
                                    "language": lang_pref,
                                    "consent_retain_audio": str(consent_audio).lower(),
                                    "idempotency_key": f"st-{active_q['id']}-{len(audio_val.getvalue())}",
                                    "candidate_session_id": candidate_session_id,
                                }
                                with st.spinner("Transcribing speech..."):
                                    try:
                                        r = httpx.post(f"{voice_base}/sessions/{active_id}/transcribe", files=files, data=data, timeout=60.0)
                                        if r.status_code < 400:
                                            t_json = r.json()
                                            st.session_state[f"p10_vt_id_{active_q['id']}"] = t_json["voice_turn_id"]
                                            st.session_state[f"p10_vt_txt_{active_q['id']}"] = t_json["transcription"]["transcript"]
                                        else:
                                            st.error(r.text)
                                    except Exception as exc:
                                        st.error(str(exc))

                            draft_txt = st.session_state.get(f"p10_vt_txt_{active_q['id']}", "")
                            if draft_txt:
                                edited_txt = st.text_area(
                                    "Review & Edit Transcript",
                                    value=draft_txt,
                                    key=f"p10_edit_txt_{active_q['id']}",
                                )
                                if st.button("Submit Voice Answer", key=f"p10_st_submit_{active_q['id']}"):
                                    with st.spinner("Submitting to AI Interviewer & generating speech..."):
                                        ok_vs, vs_res = _api_post(
                                            f"{voice_base}/sessions/{active_id}/submit",
                                            payload={
                                                "voice_turn_id": st.session_state.get(f"p10_vt_id_{active_q['id']}"),
                                                "question_id": active_q["id"],
                                                "transcript_text": edited_txt,
                                                "candidate_session_id": candidate_session_id,
                                                "generate_tts": True,
                                            },
                                        )
                                    if ok_vs and isinstance(vs_res, dict):
                                        if vs_res.get("tts_audio_base64"):
                                            st.session_state["p10_latest_tts_b64"] = vs_res["tts_audio_base64"]
                                        elif vs_res.get("tts_error"):
                                            st.warning(f"Answer saved, but TTS failed: {vs_res['tts_error']}")
                                        st.rerun()
                                    else:
                                        st.error(str(vs_res))

                        ok_vt, vt_list = _api_get(
                            f"{voice_base}/sessions/{active_id}/turns",
                            params={"candidate_session_id": candidate_session_id},
                        )
                        if ok_vt and isinstance(vt_list, list) and vt_list:
                            latest_vt = vt_list[-1]
                            dm = latest_vt.get("delivery_metrics")
                            if isinstance(dm, dict):
                                st.caption(
                                    f"Voice Delivery (separate from technical score): "
                                    f"Words: {dm.get('word_count', 0)} | "
                                    f"Pace: {dm.get('speaking_pace_wpm') or 'N/A'} WPM | "
                                    f"Filler words: {dm.get('filler_word_count') if dm.get('filler_word_count') is not None else 'N/A'}"
                                )
                    else:
                        answer_text = st.chat_input(
                            "Type your answer and press Enter to submit...",
                            key=f"p9_chat_input_{active_q['id']}",
                        )
                        if answer_text:
                            with st.spinner("AI Interviewer is evaluating and preparing the next turn..."):
                                ok_ans, turn_res = _api_post(
                                    f"{base}/sessions/{active_id}/answer",
                                    payload={
                                        "question_id": active_q["id"],
                                        "answer_text": answer_text,
                                        "input_source": "text",
                                    },
                                )
                            if ok_ans:
                                st.session_state["active_interview_turn"] = turn_res
                                st.rerun()
                            else:
                                st.error(str(turn_res))

            if sess["status"] in {"IN_PROGRESS", "PAUSED"}:
                with st.expander("Recording & Transcript Consent Controls (Optional)", expanded=False):
                    st.caption(
                        "Separate Consent: Recording and transcript storage are disabled by default. "
                        "You can participate without agreeing to either. Stored recordings can be deleted anytime from Interview History."
                    )
                    rc1, rc2 = st.columns(2)
                    with rc1:
                        rec_type_choice = st.radio(
                            "Recording Format",
                            options=["audio", "video_audio"],
                            format_func=lambda x: "Audio-Only Recording" if x == "audio" else "Video + Audio Recording",
                            key=f"p13_rectype_{active_id}",
                        )
                        rec_consent = st.checkbox(
                            "I consent to recording this interview session for private playback.",
                            value=False,
                            key=f"p13_recconsent_{active_id}",
                        )
                    with rc2:
                        tr_consent = st.checkbox(
                            "I consent to generating & storing a speaker-labeled transcript.",
                            value=False,
                            key=f"p13_trconsent_{active_id}",
                        )
                        if st.button("Save Transcript Consent", key=f"p13_save_trc_{active_id}"):
                            rec_base = f"{backend_url.rstrip('/')}/api/v1/recordings"
                            ok_tc, tc_res = _api_post(
                                f"{rec_base}/sessions/{active_id}/transcript/consent",
                                payload={"consent_granted": tr_consent, "candidate_session_id": candidate_session_id},
                            )
                            if ok_tc:
                                st.success("Transcript consent preference saved.")
                            else:
                                st.error(str(tc_res))

                    render_recording_controls_widget(
                        backend_url=backend_url,
                        session_id=active_id,
                        candidate_session_id=candidate_session_id,
                        recording_type=rec_type_choice,
                        consent_granted=rec_consent,
                        interview_status=sess["status"],
                    )

                if fb_mode == "simulation":
                    st.caption(
                        "Simulation Mode active: detailed answer scores and ideal answers are hidden until the interview completes."
                    )
                else:
                    ok_evals, evals = _api_get(f"{eval_base}/sessions/{active_id}")
                    if ok_evals and isinstance(evals, list) and evals:
                        st.markdown("#### Practice Mode — Answer Feedback")
                        for idx, ev in enumerate(evals, start=1):
                            with st.expander(
                                f"Answer #{idx} — Score: {ev.get('overall_score') if ev.get('overall_score') is not None else 'N/A'}",
                                expanded=(idx == 1),
                            ):
                                _render_evaluation_card(ev, eval_base, active_id)

            if sess["status"] == "COMPLETED":
                _render_final_report(base, active_id, candidate_session_id)
                bench_base = f"{backend_url.rstrip('/')}/api/v1/benchmarks"
                st.divider()
                st.markdown("### Internal Practice Benchmark Results (Phase 15)")
                ok_bm, bm = _api_get(
                    f"{bench_base}/sessions/{active_id}",
                    params={
                        "target_level": st.session_state.get("p15_selected_level", "Internship"),
                        "simulation_type": st.session_state.get("p15_selected_sim_type"),
                        "candidate_session_id": candidate_session_id,
                    },
                )
                if ok_bm and isinstance(bm, dict):
                    b1, b2, b3, b4 = st.columns(4)
                    b1.metric("Benchmark Band", bm.get("benchmark_band", "N/A"))
                    b2.metric("Score", f"{bm['overall_score']:.1f}/100" if bm.get("overall_score") is not None else "Insufficient")
                    b3.metric("Role Profile", bm.get("benchmark_profile", "N/A"))
                    b4.metric("Coverage", f"{bm.get('evaluation_coverage_pct', 0.0):.0f}%")

                    dims = bm.get("dimension_comparisons") or []
                    if dims:
                        st.table(
                            [
                                {
                                    "Dimension": d["dimension"],
                                    "Candidate": d["candidate_score"] if d.get("candidate_score") is not None else "N/A",
                                    "Expected": d["expected_benchmark"],
                                    "Diff": d["difference"] if d.get("difference") is not None else "N/A",
                                    "Status": d["status"],
                                }
                                for d in dims
                            ]
                        )
                    st.write(
                        f"**Recommended Next Practice:** {', '.join(bm.get('recommended_categories') or [])} "
                        f"at **{bm.get('recommended_difficulty', 'Medium')}** difficulty "
                        f"(Topics: {', '.join(bm.get('recommended_topics') or ['Core fundamentals'])})"
                    )
                    st.caption(bm.get("disclaimer", ""))

                ok_hist_bm, all_sess = _api_get(
                    f"{base}/sessions",
                    params={"candidate_session_id": candidate_session_id, "limit": 20},
                )
                other_completed = [
                    s for s in (all_sess if ok_hist_bm and isinstance(all_sess, list) else [])
                    if s.get("status") == "COMPLETED" and s["id"] != active_id
                ]
                if other_completed:
                    prev_map = {
                        f"{s['target_role']} ({s['category']} / {s['difficulty']}) [{s['id'][:8]}]": s["id"]
                        for s in other_completed
                    }
                    prev_lbl = st.selectbox("Compare Against Previous Simulation", list(prev_map.keys()), key=f"p15_cmp_prev_{active_id}")
                    if st.button("Compare Benchmark History", key=f"p15_cmp_btn_{active_id}"):
                        ok_hc, hc = _api_get(
                            f"{bench_base}/compare",
                            params={
                                "previous_session_id": prev_map[prev_lbl],
                                "latest_session_id": active_id,
                                "candidate_session_id": candidate_session_id,
                            },
                        )
                        if ok_hc and isinstance(hc, dict):
                            st.write(
                                f"**Previous:** {hc.get('previous_band')} ({hc.get('previous_score')}) -> "
                                f"**Latest:** {hc.get('latest_band')} ({hc.get('latest_score')}) | "
                                f"**Delta:** {hc.get('score_difference')}"
                            )
                            for w in hc.get("comparability_warnings") or []:
                                st.warning(w)
                rec_base = f"{backend_url.rstrip('/')}/api/v1/recordings"
                st.divider()
                st.markdown("### Session Recording & Transcript Archive")

                ok_tr, tr_data = _api_get(
                    f"{rec_base}/sessions/{active_id}/transcript",
                    params={"candidate_session_id": candidate_session_id},
                )
                tr_segments: list[dict[str, Any]] = []
                if ok_tr and isinstance(tr_data, dict):
                    tr_segments = tr_data.get("segments_corrected") or tr_data.get("segments_original") or []

                if st.button("Generate / Refresh Consented Transcript", key=f"p13_gen_tr_{active_id}"):
                    ok_gt, gt_res = _api_post(
                        f"{rec_base}/sessions/{active_id}/transcript/generate?candidate_session_id={candidate_session_id}"
                    )
                    if ok_gt:
                        st.rerun()
                    else:
                        st.warning(str(gt_res))

                ok_recs, recs = _api_get(
                    f"{rec_base}/sessions/{active_id}",
                    params={"candidate_session_id": candidate_session_id},
                )
                saved_recs = [r for r in (recs if ok_recs and isinstance(recs, list) else []) if r.get("recording_state") == "SAVED"]
                for r in saved_recs:
                    ok_pb, pb = _api_post(
                        f"{rec_base}/{r['id']}/playback-url?candidate_session_id={candidate_session_id}"
                    )
                    if ok_pb and isinstance(pb, dict):
                        pb_url = pb["playback_url"]
                        if pb_url.startswith("/"):
                            pb_url = f"{backend_url.rstrip('/')}{pb_url}"
                        st.markdown(f"**Recording `{r['id'][:8]}` ({r['recording_type']}, {r.get('file_format')})**")
                        render_media_player_with_transcript_seek(
                            playback_url=pb_url,
                            recording_type=r["recording_type"],
                            segments=tr_segments,
                        )
                        if st.checkbox(f"Confirm delete recording {r['id'][:8]}", key=f"p13_del_rec_chk_{r['id']}"):
                            if st.button(f"Delete Recording {r['id'][:8]}", key=f"p13_del_rec_btn_{r['id']}"):
                                try:
                                    dr = httpx.delete(
                                        f"{rec_base}/{r['id']}",
                                        params={"confirm": "true", "candidate_session_id": candidate_session_id},
                                        timeout=15.0,
                                    )
                                    if dr.status_code < 400:
                                        st.success("Recording deleted.")
                                        st.rerun()
                                    else:
                                        st.error(dr.text)
                                except Exception as exc:
                                    st.error(str(exc))

                if tr_segments:
                    with st.expander("Transcript Viewer & Correction", expanded=False):
                        edited_rows: list[dict[str, Any]] = []
                        for idx, seg in enumerate(tr_segments):
                            ts = f"{seg.get('timestamp_seconds')}s" if seg.get("timestamp_seconds") is not None else "-"
                            new_txt = st.text_input(
                                f"[{ts}] {seg['speaker']} (Turn {seg['turn_number']})",
                                value=seg["text"],
                                key=f"p13_seg_{active_id}_{idx}",
                            )
                            row_copy = dict(seg)
                            row_copy["text"] = new_txt
                            edited_rows.append(row_copy)
                        if st.button("Save Transcript Corrections", key=f"p13_save_corr_{active_id}"):
                            try:
                                pr = httpx.patch(
                                    f"{rec_base}/sessions/{active_id}/transcript",
                                    json={"segments": edited_rows, "candidate_session_id": candidate_session_id},
                                    timeout=15.0,
                                )
                                if pr.status_code < 400:
                                    st.success("Transcript corrections saved (original preserved).")
                                    st.rerun()
                                else:
                                    st.error(pr.text)
                            except Exception as exc:
                                st.error(str(exc))
                        if st.checkbox("Confirm delete transcript", key=f"p13_del_tr_chk_{active_id}"):
                            if st.button("Delete Transcript", key=f"p13_del_tr_btn_{active_id}"):
                                try:
                                    dt = httpx.delete(
                                        f"{rec_base}/sessions/{active_id}/transcript",
                                        params={"confirm": "true", "candidate_session_id": candidate_session_id},
                                        timeout=15.0,
                                    )
                                    if dt.status_code < 400:
                                        st.success("Transcript deleted.")
                                        st.rerun()
                                    else:
                                        st.error(dt.text)
                                except Exception as exc:
                                    st.error(str(exc))

    st.divider()
    _render_history_and_comparison(base, candidate_session_id)
