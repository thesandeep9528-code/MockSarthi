"""Minimal Streamlit Analytics & Interview Readiness Dashboard (Phase 14)."""

from typing import Any, Optional

import httpx
import streamlit as st


def _get_json(url: str, params: dict[str, Any]) -> tuple[bool, Any]:
    try:
        r = httpx.get(url, params=params, timeout=15.0)
        if r.status_code >= 400:
            return False, r.text
        return True, r.json()
    except Exception as exc:
        return False, str(exc)


def render_analytics_panel(backend_url: str) -> None:
    """Render Phase 14 Performance Analytics, Mistake Patterns, Readiness & Roadmap."""
    st.divider()
    st.subheader("Performance Analytics & Interview Readiness (Phase 14)")

    candidate_session_id = st.session_state.get("mocksarthi_session_id", "streamlit-local-session")
    base = f"{backend_url.rstrip('/')}/api/v1/analytics"

    col_f1, col_f2 = st.columns([3, 1])
    with col_f1:
        role_filter = st.text_input(
            "Target Role Filter (Optional)",
            value="",
            placeholder="Leave blank for all roles",
            key="p14_role_filter",
        )
    with col_f2:
        if st.button("Refresh Analytics", key="p14_refresh"):
            try:
                httpx.post(
                    f"{base}/refresh",
                    params={
                        "candidate_session_id": candidate_session_id,
                        **({"target_role": role_filter.strip()} if role_filter.strip() else {}),
                    },
                    timeout=15.0,
                )
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    params: dict[str, Any] = {"candidate_session_id": candidate_session_id}
    if role_filter.strip():
        params["target_role"] = role_filter.strip()

    ok_ov, ov = _get_json(f"{base}/overview", params)
    if not ok_ov or not isinstance(ov, dict):
        st.info(f"Analytics unavailable: {ov}")
        return

    if ov.get("total_sessions", 0) == 0:
        st.info("Complete at least one mock interview above to view Performance Analytics & Readiness.")
        return

    tab_ov, tab_perf, tab_mistakes, tab_ready, tab_road = st.tabs(
        ["Overview", "Performance & Trends", "Mistake Patterns", "Readiness", "Preparation Roadmap"]
    )

    with tab_ov:
        readiness = ov.get("readiness") or {}
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Completed Interviews", str(ov.get("completed_interviews", 0)))
        c2.metric("Evaluated Answers", str(ov.get("evaluated_answers", 0)))
        c3.metric("Overall Trend", str(ov.get("overall_trend", "insufficient_data")).replace("_", " ").title())
        c4.metric("Readiness", readiness.get("overall_label", "Insufficient Evidence"))

        avg_txt = f"{ov['overall_average_score']:.1f}/100" if ov.get("overall_average_score") is not None else "N/A"
        st.write(
            f"**Average Score:** {avg_txt} | "
            f"**Strongest Category:** {ov.get('strongest_category') or 'Insufficient data'} | "
            f"**Weakest Category:** {ov.get('weakest_category') or 'Insufficient data'}"
        )
        if ov.get("excluded_failed_evaluations") or ov.get("excluded_low_confidence_evaluations"):
            st.caption(
                f"Excluded from calculations: {ov.get('excluded_failed_evaluations', 0)} failed/pending, "
                f"{ov.get('excluded_low_confidence_evaluations', 0)} low-confidence evaluation(s)."
            )

    with tab_perf:
        ok_cat, cats = _get_json(f"{base}/categories", params)
        if ok_cat and isinstance(cats, list) and cats:
            st.markdown("**Category-Wise Average Scores:**")
            st.bar_chart({c["category"]: c["average_score"] for c in cats})
            for c in cats:
                st.write(
                    f"- **{c['category']}**: {c['average_score']:.1f}/100 "
                    f"(min {c['min_score']:.1f}, max {c['max_score']:.1f}, {c['evaluated_answers']} answers)"
                )
        else:
            st.caption("Insufficient category evidence yet (minimum 2 reliable answers per category).")

        diffs = ov.get("difficulty_breakdown") or []
        if diffs:
            st.markdown("**Difficulty-Wise Performance:**")
            for d in diffs:
                st.write(f"- **{d['difficulty']}**: {d['average_score']:.1f}/100 ({d['evaluated_answers']} answers)")

        coding = ov.get("coding_performance") or {}
        if coding.get("available"):
            st.markdown(f"**Coding Performance** ({coding['evaluated_coding_answers']} answers, avg {coding.get('average_overall_score')}/100)")

        voice = ov.get("voice_delivery") or {}
        if voice.get("available"):
            st.markdown(
                f"**Voice Delivery (Separate from Technical):** {voice['voice_turns_count']} turns | "
                f"Pace: {voice.get('average_speaking_pace_wpm') or 'N/A'} WPM | "
                f"Fillers/min: {voice.get('average_filler_words_per_min') or 'N/A'}"
            )

        ok_tr, trends = _get_json(f"{base}/trends", params)
        if ok_tr and isinstance(trends, list) and len(trends) >= 2:
            scored_pts = {
                f"{p['created_at'][:10]} ({p['session_id'][:6]})": p["overall_score"]
                for p in trends
                if p.get("overall_score") is not None
            }
            if scored_pts:
                st.markdown("**Progress Over Time:**")
                st.line_chart(scored_pts)

            comp_map = {
                f"{p['created_at'][:10]} | {p['target_role']} ({p['category']}/{p['difficulty']}) [{p['session_id'][:6]}]": p["session_id"]
                for p in trends
            }
            keys = list(comp_map.keys())
            sc1, sc2 = st.columns(2)
            a_lbl = sc1.selectbox("Attempt A", keys, index=0, key="p14_cmp_a")
            b_lbl = sc2.selectbox("Attempt B", keys, index=len(keys) - 1, key="p14_cmp_b")
            if comp_map[a_lbl] != comp_map[b_lbl] and st.button("Compare Attempts Fairly", key="p14_cmp_btn"):
                ok_c, cmp_res = _get_json(
                    f"{base}/compare",
                    {
                        "candidate_session_id": candidate_session_id,
                        "session_a_id": comp_map[a_lbl],
                        "session_b_id": comp_map[b_lbl],
                    },
                )
                if ok_c and isinstance(cmp_res, dict):
                    st.write(
                        f"**Comparable:** {'Yes' if cmp_res.get('comparable') else 'Partial'} | "
                        f"**Score Delta:** {cmp_res.get('score_delta') if cmp_res.get('score_delta') is not None else 'N/A'}"
                    )
                    for w in cmp_res.get("comparability_warnings") or []:
                        st.warning(w)

    with tab_mistakes:
        ok_m, mistakes = _get_json(f"{base}/mistakes", params)
        if ok_m and isinstance(mistakes, list) and mistakes:
            for m in mistakes:
                st.write(
                    f"- **[{m['severity'].upper()}] {m['pattern_label']}** — "
                    f"{m['occurrences']}x across {m['session_count']} session(s) | Trend: `{m['trend']}`"
                )
        else:
            st.caption("No recurring mistake patterns detected yet.")

    with tab_ready:
        r_data = ov.get("readiness") or {}
        st.markdown(
            f"**Overall Readiness:** `{r_data.get('overall_label')}` "
            f"({r_data.get('overall_score') if r_data.get('overall_score') is not None else 'Insufficient Evidence'})"
        )
        for ind in r_data.get("indicators") or []:
            sc_txt = f"{ind['score']:.1f}/100" if ind.get("score") is not None else "N/A"
            st.write(f"- **{ind['domain']}**: `{ind['label']}` ({sc_txt}) — {ind['evidence_summary']}")
        st.caption(r_data.get("disclaimer", ""))

    with tab_road:
        ok_rd, roadmap = _get_json(f"{base}/roadmap", params)
        if ok_rd and isinstance(roadmap, list) and roadmap:
            for item in roadmap:
                with st.expander(f"[{item['priority'].upper()}] {item['skill_or_topic']} — `{item['completion_status']}`"):
                    st.write(f"**Why needed:** {item['why_needed']}")
                    st.write(f"**Suggested Activity:** {item['suggested_activity']} ({item['suggested_question_type']} / {item['target_difficulty']})")
                    new_st = st.selectbox(
                        "Status",
                        options=["Not Started", "In Progress", "Completed"],
                        index=["Not Started", "In Progress", "Completed"].index(item["completion_status"]),
                        key=f"p14_rm_st_{item['id']}",
                    )
                    if new_st != item["completion_status"] and st.button("Save Status", key=f"p14_rm_btn_{item['id']}"):
                        try:
                            pr = httpx.patch(
                                f"{base}/roadmap/{item['id']}",
                                json={"completion_status": new_st, "candidate_session_id": candidate_session_id},
                                timeout=10.0,
                            )
                            if pr.status_code < 400:
                                st.rerun()
                            else:
                                st.error(pr.text)
                        except Exception as exc:
                            st.error(str(exc))
        else:
            st.caption("No roadmap items generated yet.")

    _render_personalization_section(backend_url, candidate_session_id, role_filter)


def _render_personalization_section(
    backend_url: str,
    candidate_session_id: str,
    role_filter: str,
) -> None:
    """Compact Phase 17 Personalization, Next Practice, Daily Plan & Retention section."""
    st.divider()
    st.subheader("Personalization & Continuous Learning (Phase 17)")
    p_base = f"{backend_url.rstrip('/')}/api/v1/personalization"
    p_params: dict[str, Any] = {"candidate_session_id": candidate_session_id}
    if role_filter.strip():
        p_params["target_role"] = role_filter.strip()

    ok_p, prof = _get_json(f"{p_base}/profile", p_params)
    if not ok_p or not isinstance(prof, dict):
        st.caption(f"Personalization profile unavailable: {prof}")
        return

    # A. My Preparation Profile & E. Interview Suggestions
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**My Preparation Profile**")
        st.write(
            f"- **Target Role:** {prof.get('target_role') or 'Not specified'}\n"
            f"- **Strongest Skills:** {', '.join(prof.get('strongest_topics') or ['Insufficient evidence'])}\n"
            f"- **Weakest Skills:** {', '.join(prof.get('weakest_topics') or ['Insufficient evidence'])}\n"
            f"- **Improving Topics:** {', '.join(prof.get('improving_topics') or ['Insufficient evidence'])}"
        )
    with c2:
        sug = prof.get("interview_suggestions") or {}
        st.markdown("**Personalized Interview Suggestions**")
        st.write(
            f"- **Recommended Type:** {sug.get('recommended_interview_type', 'Mixed Technical + HR Interview')}\n"
            f"- **Recommended Difficulty:** {sug.get('recommended_difficulty', 'Adaptive')}\n"
            f"- **Categories:** {', '.join(sug.get('recommended_categories') or ['Technical'])}\n"
            f"- **Why:** {sug.get('rationale', '')}"
        )

    # B. Recommended Next Practice
    ok_rec, recs = _get_json(f"{p_base}/recommendations", p_params)
    if ok_rec and isinstance(recs, list) and recs:
        with st.expander("Recommended Next Practice", expanded=False):
            for r in recs[:4]:
                st.write(
                    f"- **[{r['priority']}] {r['topic']}** — {r['recommended_activity']} "
                    f"({r['suggested_difficulty']}, ~{r['estimated_practice_minutes']}m): {r['reason']}"
                )

    # C. Daily Preparation Plan
    with st.expander("Daily Preparation Plan", expanded=False):
        pc1, pc2, pc3 = st.columns(3)
        with pc1:
            daily_mins = st.number_input("Daily Minutes", min_value=15, max_value=240, value=45, step=15, key="p17_daily_mins")
        with pc2:
            pref_dur = st.number_input("Session Minutes", min_value=10, max_value=90, value=20, step=5, key="p17_pref_dur")
        with pc3:
            focus = st.text_input("Focus", value="Weaknesses & Role Readiness", key="p17_focus")

        if st.button("Generate / Update Daily Plan", key="p17_gen_plan"):
            try:
                resp = httpx.post(
                    f"{p_base}/plan",
                    json={
                        "candidate_session_id": candidate_session_id,
                        "target_role": prof.get("target_role") or "Software Developer",
                        "daily_minutes": int(daily_mins),
                        "preferred_duration_minutes": int(pref_dur),
                        "preparation_focus": focus.strip() or "Balanced",
                    },
                    timeout=15.0,
                )
                if resp.status_code < 400:
                    st.rerun()
                else:
                    st.error(resp.text)
            except Exception as exc:
                st.error(str(exc))

        ok_pl, plan = _get_json(f"{p_base}/plan", {"candidate_session_id": candidate_session_id})
        if ok_pl and isinstance(plan, dict) and plan.get("tasks"):
            st.caption(f"Planned: {plan.get('total_planned_minutes', 0)}/{plan.get('daily_minutes', 0)} mins")
            for t in plan["tasks"]:
                st.write(
                    f"- **{t['topic']}** ({t['activity_type']}, {t['estimated_minutes']}m, `{t['completion_status']}`)"
                )

    # D. Learning Progress & Knowledge Retention
    ok_lh, lh = _get_json(f"{p_base}/learning-history", {"candidate_session_id": candidate_session_id})
    if ok_lh and isinstance(lh, dict) and lh.get("topics"):
        with st.expander("Learning Progress & Topic Retention", expanded=False):
            for top in lh["topics"][:8]:
                sc = f"{top['latest_score']:.1f}/100" if top.get("latest_score") is not None else "N/A"
                st.write(
                    f"- **{top['topic_name']}** ({top['category']}): `{top['retention_status']}` | "
                    f"Latest: {sc} ({top['attempt_count']} attempt(s))"
                )
