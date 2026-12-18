"""Minimal Streamlit component for PDF resume upload and profile inspection."""

from typing import Any, Optional

import httpx
import streamlit as st


def upload_resume_to_backend(
    backend_url: str,
    filename: str,
    file_bytes: bytes,
    session_id: str,
    force_reanalyze: bool = False,
    timeout: float = 60.0,
) -> tuple[bool, dict[str, Any] | str]:
    """Send a PDF resume to the FastAPI upload endpoint."""
    url = f"{backend_url.rstrip('/')}/api/v1/resumes/upload"
    files = {"file": (filename, file_bytes, "application/pdf")}
    data = {
        "session_id": session_id,
        "force_reanalyze": str(force_reanalyze).lower(),
    }
    try:
        response = httpx.post(url, files=files, data=data, timeout=timeout)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except Exception:
                detail = response.text
            return False, f"Upload failed ({response.status_code}): {detail}"
        return True, response.json()
    except httpx.HTTPError as exc:
        return False, f"Backend request failed: {exc}"
    except Exception as exc:
        return False, f"Unexpected error: {exc}"


def fetch_resume_list(backend_url: str, timeout: float = 5.0) -> tuple[bool, list[dict[str, Any]] | str]:
    """Fetch previously uploaded resumes from the backend."""
    url = f"{backend_url.rstrip('/')}/api/v1/resumes"
    try:
        response = httpx.get(url, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load resumes ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def fetch_resume_detail(backend_url: str, resume_id: str, timeout: float = 5.0) -> tuple[bool, dict[str, Any] | str]:
    """Fetch a single resume analysis result by ID."""
    url = f"{backend_url.rstrip('/')}/api/v1/resumes/{resume_id}"
    try:
        response = httpx.get(url, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load resume ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def _render_candidate_profile(profile: dict[str, Any]) -> None:
    """Render extracted CandidateProfile sections separately."""
    personal = profile.get("personal_information") or {}
    st.markdown("#### Personal Information")
    personal_fields = {
        "Full Name": personal.get("full_name"),
        "Email": personal.get("email"),
        "Phone": personal.get("phone_number"),
        "Location": personal.get("location"),
        "LinkedIn": personal.get("linkedin_url"),
        "GitHub": personal.get("github_url"),
        "Portfolio": personal.get("portfolio_url"),
    }
    present_personal = {k: v for k, v in personal_fields.items() if v}
    if present_personal:
        for label, val in present_personal.items():
            st.write(f"- **{label}:** {val}")
    else:
        st.caption("No personal information found in the resume.")

    st.markdown("#### Skills")
    skills = profile.get("skills") or {}
    skill_groups = [
        ("Programming Languages", skills.get("programming_languages", [])),
        ("Frameworks", skills.get("frameworks", [])),
        ("Libraries", skills.get("libraries", [])),
        ("Databases", skills.get("databases", [])),
        ("AI / ML / GenAI", skills.get("ai_ml_genai_skills", [])),
        ("Developer Tools", skills.get("developer_tools", [])),
        ("Other Technical Skills", skills.get("other_technical_skills", [])),
        ("Explicit Soft Skills", skills.get("soft_skills", [])),
    ]
    any_skill = False
    for group_name, items in skill_groups:
        if items:
            any_skill = True
            st.write(f"- **{group_name}:** {', '.join(items)}")
    if not any_skill:
        st.caption("No explicit skills extracted.")

    st.markdown("#### Education")
    education = profile.get("education") or []
    if education:
        for idx, edu in enumerate(education, start=1):
            degree = edu.get("degree") or "Degree not specified"
            institution = edu.get("institution") or "Institution not specified"
            year = edu.get("graduation_year") or "N/A"
            grade = edu.get("cgpa_or_percentage")
            line = f"{idx}. **{degree}** — {institution} (Graduation: {year}"
            if grade:
                line += f", Score: {grade}"
            line += ")"
            st.write(line)
    else:
        st.caption("No education entries found.")

    st.markdown("#### Projects")
    projects = profile.get("projects") or []
    if projects:
        for proj in projects:
            st.write(f"**{proj.get('project_name', 'Untitled Project')}**")
            if proj.get("description"):
                st.write(proj["description"])
            if proj.get("technologies_used"):
                st.write(f"- *Technologies:* {', '.join(proj['technologies_used'])}")
            if proj.get("key_features"):
                st.write(f"- *Key Features:* {'; '.join(proj['key_features'])}")
            if proj.get("stated_contribution"):
                st.write(f"- *Contribution:* {proj['stated_contribution']}")
            if proj.get("challenges_or_achievements"):
                st.write(
                    f"- *Challenges / Achievements:* {'; '.join(proj['challenges_or_achievements'])}"
                )
    else:
        st.caption("No projects found.")

    st.markdown("#### Experience")
    experience = profile.get("experience") or []
    if experience:
        for exp in experience:
            role = exp.get("role") or "Role not specified"
            company = exp.get("company_name") or "Company not specified"
            duration = exp.get("duration") or "Duration not specified"
            st.write(f"**{role}** at **{company}** ({duration})")
            if exp.get("employment_details"):
                st.write(f"- *Details:* {exp['employment_details']}")
            for resp in exp.get("responsibilities", []):
                st.write(f"  - {resp}")
    else:
        st.caption("No work or internship experience found.")

    additional = profile.get("additional_information") or {}
    certs = additional.get("certifications", [])
    achievements = additional.get("achievements", [])
    extra = additional.get("extracurricular_activities", [])
    if certs or achievements or extra:
        st.markdown("#### Additional Information")
        if certs:
            st.write(f"- **Certifications:** {', '.join(certs)}")
        if achievements:
            st.write(f"- **Achievements:** {', '.join(achievements)}")
        if extra:
            st.write(f"- **Extracurricular Activities:** {', '.join(extra)}")

    notes = profile.get("extraction_notes") or []
    if notes:
        st.markdown("#### Extraction Notes")
        for note in notes:
            st.info(note)


def render_resume_panel(backend_url: str) -> None:
    """Render the Resume Intelligence upload and inspection section."""
    st.divider()
    st.subheader("Resume Intelligence (Phase 2)")

    if "mocksarthi_session_id" not in st.session_state:
        st.session_state["mocksarthi_session_id"] = "streamlit-local-session"

    uploaded_file = st.file_uploader("Upload Candidate Resume (PDF only)", type=["pdf"])
    force_reanalyze = st.checkbox("Force fresh AI analysis (skip duplicate cache)", value=False)

    if st.button("Analyze Resume", disabled=uploaded_file is None):
        if uploaded_file is not None:
            with st.spinner("Validating PDF, extracting text, and analyzing with OpenAI..."):
                ok, result = upload_resume_to_backend(
                    backend_url=backend_url,
                    filename=uploaded_file.name,
                    file_bytes=uploaded_file.getvalue(),
                    session_id=st.session_state["mocksarthi_session_id"],
                    force_reanalyze=force_reanalyze,
                )
            if ok and isinstance(result, dict):
                st.session_state["active_resume"] = result
                st.success(
                    f"Processed '{result.get('original_filename')}' "
                    f"({result.get('page_count')} page(s), status: {result.get('processing_status')})."
                )
            else:
                st.error(str(result))

    active_resume: Optional[dict[str, Any]] = st.session_state.get("active_resume")
    if active_resume and active_resume.get("structured_profile"):
        if active_resume.get("reused_cached_analysis"):
            st.caption("Loaded cached structured profile for identical resume content.")
        _render_candidate_profile(active_resume["structured_profile"])

    st.markdown("#### Previously Uploaded Resumes")
    ok_list, resumes_or_err = fetch_resume_list(backend_url)
    if not ok_list:
        st.caption(f"Saved resumes unavailable: {resumes_or_err}")
    elif isinstance(resumes_or_err, list) and resumes_or_err:
        options = {
            f"{r['original_filename']} ({r['processing_status']}, {r['page_count']}p) — {r['id'][:8]}": r["id"]
            for r in resumes_or_err
        }
        selected_label = st.selectbox("Select a stored resume to inspect", list(options.keys()))
        if st.button("Load Selected Resume"):
            ok_detail, detail_or_err = fetch_resume_detail(backend_url, options[selected_label])
            if ok_detail and isinstance(detail_or_err, dict):
                st.session_state["active_resume"] = detail_or_err
                st.rerun()
            else:
                st.error(str(detail_or_err))
    else:
        st.caption("No resumes uploaded yet.")
