"""Minimal Streamlit component for Job Description Intelligence & Resume Matching."""

from typing import Any, Optional

import httpx
import streamlit as st

from frontend.components.resume_panel import fetch_resume_list


def submit_jd_for_analysis(
    backend_url: str,
    resume_id: str,
    company_name: str,
    job_title: str,
    jd_text: str,
    session_id: str,
    force_reanalyze: bool = False,
    timeout: float = 90.0,
) -> tuple[bool, dict[str, Any] | str]:
    """Send a job description to the FastAPI JD analysis endpoint."""
    url = f"{backend_url.rstrip('/')}/api/v1/jds/analyze"
    payload = {
        "resume_id": resume_id,
        "company_name": company_name,
        "job_title": job_title,
        "jd_text": jd_text,
        "session_id": session_id,
        "force_reanalyze": force_reanalyze,
    }
    try:
        response = httpx.post(url, json=payload, timeout=timeout)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except Exception:
                detail = response.text
            return False, f"JD analysis failed ({response.status_code}): {detail}"
        return True, response.json()
    except httpx.HTTPError as exc:
        return False, f"Backend request failed: {exc}"
    except Exception as exc:
        return False, f"Unexpected error: {exc}"


def fetch_jd_list(
    backend_url: str,
    resume_id: Optional[str] = None,
    timeout: float = 5.0,
) -> tuple[bool, list[dict[str, Any]] | str]:
    """Fetch saved JD analyses from the backend."""
    url = f"{backend_url.rstrip('/')}/api/v1/jds"
    params = {"resume_id": resume_id} if resume_id else {}
    try:
        response = httpx.get(url, params=params, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load JD analyses ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def fetch_jd_detail(
    backend_url: str,
    analysis_id: str,
    timeout: float = 5.0,
) -> tuple[bool, dict[str, Any] | str]:
    """Fetch a single JD analysis record by ID."""
    url = f"{backend_url.rstrip('/')}/api/v1/jds/{analysis_id}"
    try:
        response = httpx.get(url, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load JD analysis ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def _render_jd_analysis_result(result: dict[str, Any]) -> None:
    """Render extracted JD requirements, score breakdown, matches, projects, and prep plan."""
    breakdown = result.get("scoring_breakdown") or {}
    total_score = result.get("match_score")

    st.markdown(f"#### Job Fit Score: {total_score if total_score is not None else 'N/A'} / 100")
    if breakdown:
        weights = breakdown.get("weights") or {}
        st.write(
            f"- **Required Skills ({int(weights.get('required_skills', 0.45) * 100)}%):** "
            f"{breakdown.get('required_skills_score', 0)} / 100"
        )
        st.write(
            f"- **Preferred Skills ({int(weights.get('preferred_skills', 0.15) * 100)}%):** "
            f"{breakdown.get('preferred_skills_score', 0)} / 100"
        )
        st.write(
            f"- **Project Relevance ({int(weights.get('project_relevance', 0.20) * 100)}%):** "
            f"{breakdown.get('project_relevance_score', 0)} / 100"
        )
        st.write(
            f"- **Experience Alignment ({int(weights.get('experience_alignment', 0.10) * 100)}%):** "
            f"{breakdown.get('experience_alignment_score', 0)} / 100"
        )
        st.write(
            f"- **Education & Qualifications ({int(weights.get('education_qualifications', 0.10) * 100)}%):** "
            f"{breakdown.get('education_qualifications_score', 0)} / 100"
        )
        if breakdown.get("methodology_note"):
            st.caption(breakdown["methodology_note"])

    jd_profile = result.get("extracted_jd_profile") or {}
    if jd_profile:
        with st.expander("Extracted JD Requirements", expanded=False):
            info = jd_profile.get("job_information") or {}
            st.write(
                f"**{info.get('job_title') or result.get('job_title')}** at "
                f"**{info.get('company_name') or result.get('company_name')}** "
                f"({info.get('job_category') or 'General'} | {info.get('employment_type') or 'Unspecified'})"
            )
            if info.get("experience_requirements"):
                st.write(f"- **Experience:** {info['experience_requirements']}")

            req = jd_profile.get("required_skills") or {}
            for label, key in [
                ("Languages", "programming_languages"),
                ("Frameworks", "frameworks"),
                ("Libraries", "libraries"),
                ("Databases", "databases"),
                ("AI/ML/GenAI", "ai_ml_genai_technologies"),
                ("Tools", "developer_tools"),
                ("Other Technical", "other_technical_requirements"),
            ]:
                if req.get(key):
                    st.write(f"- **Required {label}:** {', '.join(req[key])}")

            pref = jd_profile.get("preferred_skills") or {}
            pref_all = (
                pref.get("optional_technical_skills", [])
                + pref.get("preferred_tools", [])
                + pref.get("additional_qualifications", [])
            )
            if pref_all:
                st.write(f"- **Preferred / Bonus:** {', '.join(pref_all)}")

    matched = result.get("matched_requirements") or []
    missing_or_weak = result.get("missing_or_weak_requirements") or []

    st.markdown("#### Matched Skills")
    if matched:
        for item in matched:
            st.write(
                f"- **{item['skill']}** ({item['requirement_type']}, "
                f"`{item['match_type']}` | `{item['evidence_status']}` | "
                f"sim={item['similarity_score']:.2f}): {item['evidence_detail']}"
            )
    else:
        st.caption("No strong skill matches found.")

    st.markdown("#### Missing or Weakly Evidenced Skills")
    if missing_or_weak:
        for item in missing_or_weak:
            st.write(
                f"- **{item['skill']}** ({item['requirement_type']}, "
                f"`{item['match_type']}` | `{item['evidence_status']}` | "
                f"sim={item['similarity_score']:.2f}): {item['evidence_detail']}"
            )
    else:
        st.caption("No missing or weak skills flagged.")

    st.markdown("#### Relevant Resume Projects")
    projects = result.get("project_relevance") or []
    if projects:
        for proj in projects:
            st.write(
                f"- **{proj['project_name']}** — Relevance: **{proj['relevance_level'].upper()}** "
                f"({proj['relevance_score']:.2f}): {proj['reasoning']}"
            )
            if proj.get("matched_requirements"):
                st.caption(f"  Addresses: {', '.join(proj['matched_requirements'])}")
    else:
        st.caption("No projects available to evaluate.")

    exp_align = result.get("experience_alignment") or {}
    edu_align = result.get("education_alignment") or {}
    if exp_align or edu_align:
        st.markdown("#### Experience & Education Alignment")
        if exp_align:
            st.write(
                f"- **Experience ({exp_align.get('alignment_status')}):** {exp_align.get('reasoning')}"
            )
        if edu_align:
            st.write(
                f"- **Education ({edu_align.get('alignment_status')}):** {edu_align.get('reasoning')}"
            )

    prep = result.get("preparation_report") or {}
    if prep:
        st.markdown("#### Preparation Recommendations & Study Roadmap")
        for heading, key in [
            ("Strong Matching Areas", "strong_matching_areas"),
            ("Missing or Weak Skills to Address", "missing_or_weak_skills"),
            ("Experience Gaps", "experience_gaps"),
            ("Key JD Requirements to Understand", "key_jd_requirements_to_understand"),
            ("Recommended Priorities", "recommended_priorities"),
            ("Study Roadmap", "study_roadmap"),
        ]:
            items = prep.get(key) or []
            if items:
                st.write(f"**{heading}:**")
                for entry in items:
                    st.write(f"  - {entry}")


def render_jd_panel(backend_url: str) -> None:
    """Render the Job Description Intelligence & Resume Matching section."""
    st.divider()
    st.subheader("Job Description Intelligence (Phase 3)")

    if "mocksarthi_session_id" not in st.session_state:
        st.session_state["mocksarthi_session_id"] = "streamlit-local-session"

    ok_resumes, resumes_or_err = fetch_resume_list(backend_url)
    if not ok_resumes:
        st.warning(f"Cannot load saved resumes: {resumes_or_err}")
        return

    completed_resumes = [
        r for r in (resumes_or_err if isinstance(resumes_or_err, list) else [])
        if r.get("processing_status") == "completed"
    ]
    if not completed_resumes:
        st.info("Upload and analyze a PDF resume above first to run Job Description matching.")
        return

    resume_options = {
        f"{r['original_filename']} ({r['page_count']}p) — {r['id'][:8]}": r["id"]
        for r in completed_resumes
    }
    selected_resume_label = st.selectbox("Select Saved Resume", list(resume_options.keys()))
    selected_resume_id = resume_options[selected_resume_label]

    company_name = st.text_input("Company Name", placeholder="e.g., Acme AI Labs")
    job_title = st.text_input("Job Title", placeholder="e.g., GenAI Intern / Backend Engineer Intern")
    jd_text = st.text_area("Paste Complete Job Description", height=200)
    force_reanalyze = st.checkbox(
        "Force fresh JD analysis (skip duplicate cache)",
        value=False,
        key="jd_force_reanalyze",
    )

    if st.button("Analyze Job Description"):
        with st.spinner("Extracting JD requirements, generating embeddings, and computing job fit..."):
            ok, result = submit_jd_for_analysis(
                backend_url=backend_url,
                resume_id=selected_resume_id,
                company_name=company_name,
                job_title=job_title,
                jd_text=jd_text,
                session_id=st.session_state["mocksarthi_session_id"],
                force_reanalyze=force_reanalyze,
            )
        if ok and isinstance(result, dict):
            st.session_state["active_jd_analysis"] = result
            st.success(
                f"Completed JD analysis for {result.get('job_title')} at {result.get('company_name')}."
            )
        else:
            st.error(str(result))

    active_jd: Optional[dict[str, Any]] = st.session_state.get("active_jd_analysis")
    if active_jd and active_jd.get("processing_status") == "completed":
        if active_jd.get("reused_cached_analysis"):
            st.caption("Loaded cached JD analysis for identical resume + job description.")
        _render_jd_analysis_result(active_jd)

    st.markdown("#### Saved JD Analyses")
    ok_jds, jds_or_err = fetch_jd_list(backend_url)
    if ok_jds and isinstance(jds_or_err, list) and jds_or_err:
        jd_options = {
            f"{j['company_name']} — {j['job_title']} (Score: {j.get('match_score', 'N/A')}) [{j['id'][:8]}]": j["id"]
            for j in jds_or_err
        }
        selected_jd_label = st.selectbox("Select a saved JD analysis to inspect", list(jd_options.keys()))
        if st.button("Load Selected JD Analysis"):
            ok_detail, detail_or_err = fetch_jd_detail(backend_url, jd_options[selected_jd_label])
            if ok_detail and isinstance(detail_or_err, dict):
                st.session_state["active_jd_analysis"] = detail_or_err
                st.rerun()
            else:
                st.error(str(detail_or_err))
    else:
        st.caption("No JD analyses saved yet.")
