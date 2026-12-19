"""Additive Streamlit UI wrapper for Multi-Round Company Hiring Simulation.

Launches each round directly into the existing Shared Interview Panel
(`active_interview_id`) so Text, Voice, Video, Avatar, Visualizer, and Recording
work unchanged across rounds.
"""

from typing import Any, Optional

import httpx
import streamlit as st

from frontend.components.jd_panel import fetch_jd_list
from frontend.components.resume_panel import fetch_resume_list


def _get(url: str, params: dict[str, Any]) -> tuple[bool, Any]:
    try:
        r = httpx.get(url, params=params, timeout=15.0)
        return (True, r.json()) if r.status_code < 400 else (False, r.text)
    except Exception as exc:
        return False, str(exc)


def _post(url: str, json: Optional[dict[str, Any]] = None, params: Optional[dict[str, Any]] = None) -> tuple[bool, Any]:
    try:
        r = httpx.post(url, json=json, params=params, timeout=90.0)
        return (True, r.json()) if r.status_code < 400 else (False, r.text)
    except Exception as exc:
        return False, str(exc)


def render_hiring_drive_panel(backend_url: str) -> None:
    """Render the 5-Round Company Hiring Simulation panel above the interview console."""
    st.divider()
    st.subheader("Multi-Round Company Hiring Simulation")
    candidate_session_id = st.session_state.get("mocksarthi_session_id", "streamlit-local-session")
    base = f"{backend_url.rstrip('/')}/api/v1/hiring-drives"

    with st.expander("Configure or Manage 5-Round Hiring Drive", expanded=False):
        ok_r, resumes = fetch_resume_list(backend_url)
        ready_resumes = [
            r for r in (resumes if ok_r and isinstance(resumes, list) else [])
            if r.get("processing_status") == "completed"
        ]
        if not ready_resumes:
            st.info("Upload and analyze a resume first to start a 5-round company hiring simulation.")
            return

        res_map = {f"{r.get('original_filename', 'Resume')} [{r['id'][:8]}]": r["id"] for r in ready_resumes}
        ok_j, jds = fetch_jd_list(backend_url)
        ready_jds = [
            j for j in (jds if ok_j and isinstance(jds, list) else [])
            if j.get("analysis_status") == "completed"
        ]
        jd_map: dict[str, Optional[str]] = {"None (Resume-Only)": None}
        for j in ready_jds:
            jd_map[f"{j.get('company_name', '')} — {j.get('job_title', '')} [{j['id'][:8]}]"] = j["id"]

        c1, c2 = st.columns(2)
        with c1:
            sel_res = st.selectbox("Resume", list(res_map.keys()), key="hd_res")
            company_name = st.text_input("Company Name", value="Target Tech Co.", key="hd_company")
            comm_mode = st.selectbox("Default Interview Mode", ["text", "voice", "video"], key="hd_mode")
        with c2:
            sel_jd = st.selectbox("Job Description (Optional)", list(jd_map.keys()), key="hd_jd")
            target_role = st.text_input("Target Role", value="GenAI Software Engineer", key="hd_role")
            q_per_round = st.number_input("Questions per Round", min_value=1, max_value=6, value=3, key="hd_qcount")

        if st.button("Create 5-Round Hiring Simulation", key="hd_create"):
            ok_c, created = _post(
                base,
                json={
                    "resume_id": res_map[sel_res],
                    "jd_analysis_id": jd_map[sel_jd],
                    "company_name": company_name.strip() or "Target Tech Co.",
                    "target_role": target_role.strip() or "GenAI Software Engineer",
                    "communication_mode": comm_mode,
                    "difficulty": "Adaptive",
                    "feedback_mode": "simulation",
                    "enable_followups": True,
                    "questions_per_round": int(q_per_round),
                    "candidate_session_id": candidate_session_id,
                },
            )
            if ok_c and isinstance(created, dict):
                st.session_state["active_hiring_drive_id"] = created["id"]
                st.success(f"Created 5-round hiring drive for {created['company_name']}.")
                st.rerun()
            else:
                st.error(str(created))

        ok_l, drives = _get(base, {"candidate_session_id": candidate_session_id, "limit": 10})
        if ok_l and isinstance(drives, list) and drives:
            drive_map = {
                f"{d['company_name']} — {d['target_role']} ({d['status']}, Round {d['current_round_number']}/5) [{d['id'][:8]}]": d["id"]
                for d in drives
            }
            active_id = st.session_state.get("active_hiring_drive_id")
            default_idx = 0
            keys = list(drive_map.keys())
            if active_id:
                for idx, k in enumerate(keys):
                    if drive_map[k] == active_id:
                        default_idx = idx
                        break
            sel_drive_lbl = st.selectbox("Active Hiring Drive", keys, index=default_idx, key="hd_select_drive")
            drive_id = drive_map[sel_drive_lbl]
            st.session_state["active_hiring_drive_id"] = drive_id

            ok_d, drive = _get(f"{base}/{drive_id}", {"candidate_session_id": candidate_session_id})
            if ok_d and isinstance(drive, dict):
                st.write(
                    f"**Drive Status:** `{drive['status']}` | "
                    f"**Overall Score:** `{drive['overall_score'] if drive.get('overall_score') is not None else 'Pending'}` | "
                    f"**Decision:** `{drive['hiring_decision']}`"
                )
                for rnd in drive.get("rounds") or []:
                    rnum = rnd["round_number"]
                    rstat = rnd["status"]
                    score_txt = f" | Score: {rnd['round_score']:.1f}/100" if rnd.get("round_score") is not None else ""
                    st.write(f"**Round {rnum}: {rnd['round_name']}** (`{rnd['round_category']}`, `{rstat}`{score_txt})")

                    col_a, col_b = st.columns(2)
                    if rstat in {"READY", "IN_PROGRESS"}:
                        if col_a.button(
                            f"{'Resume' if rstat == 'IN_PROGRESS' else 'Start'} Round {rnum}",
                            key=f"hd_start_{drive_id}_{rnum}",
                        ):
                            with st.spinner(f"Preparing Round {rnum} ({rnd['round_name']})..."):
                                ok_s, s_res = _post(
                                    f"{base}/{drive_id}/rounds/{rnum}/start",
                                    params={"candidate_session_id": candidate_session_id},
                                )
                            if ok_s and isinstance(s_res, dict):
                                st.session_state["active_interview_id"] = s_res["session"]["id"]
                                if s_res.get("initial_turn"):
                                    st.session_state["active_interview_turn"] = s_res["initial_turn"]
                                st.rerun()
                            else:
                                st.error(str(s_res))
                    if rstat == "IN_PROGRESS":
                        if col_b.button(
                            f"Sync Round {rnum} & Unlock Next",
                            key=f"hd_adv_{drive_id}_{rnum}",
                        ):
                            ok_adv, adv_res = _post(
                                f"{base}/{drive_id}/rounds/{rnum}/advance",
                                params={"candidate_session_id": candidate_session_id},
                            )
                            if ok_adv and isinstance(adv_res, dict):
                                st.success(adv_res.get("message", "Round updated."))
                                st.rerun()
                            else:
                                st.warning(str(adv_res))
