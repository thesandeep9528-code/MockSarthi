"""Minimal Streamlit component for Interview Preparation & Question Generation (Phase 4)."""

from typing import Any, Optional

import httpx
import streamlit as st

from frontend.components.jd_panel import fetch_jd_list
from frontend.components.resume_panel import fetch_resume_list

INTERVIEW_CATEGORIES = [
    "Technical",
    "Project-Based",
    "Coding",
    "Problem-Solving",
    "HR",
    "Behavioral",
    "Scenario-Based",
    "Mixed",
]

DIFFICULTY_LEVELS = ["Easy", "Medium", "Hard", "Adaptive"]


def generate_questions_from_backend(
    backend_url: str,
    payload: dict[str, Any],
    timeout: float = 90.0,
) -> tuple[bool, dict[str, Any] | str]:
    """Call POST /api/v1/questions/generate."""
    url = f"{backend_url.rstrip('/')}/api/v1/questions/generate"
    try:
        response = httpx.post(url, json=payload, timeout=timeout)
        if response.status_code >= 400:
            try:
                detail = response.json().get("detail", response.text)
            except Exception:
                detail = response.text
            return False, f"Question generation failed ({response.status_code}): {detail}"
        return True, response.json()
    except httpx.HTTPError as exc:
        return False, f"Backend request failed: {exc}"
    except Exception as exc:
        return False, f"Unexpected error: {exc}"


def fetch_question_sets(
    backend_url: str,
    resume_id: Optional[str] = None,
    timeout: float = 5.0,
) -> tuple[bool, list[dict[str, Any]] | str]:
    """Fetch saved question sets from GET /api/v1/questions/sets."""
    url = f"{backend_url.rstrip('/')}/api/v1/questions/sets"
    params = {"resume_id": resume_id} if resume_id else {}
    try:
        response = httpx.get(url, params=params, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load question sets ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def fetch_question_set_detail(
    backend_url: str,
    question_set_id: str,
    timeout: float = 5.0,
) -> tuple[bool, dict[str, Any] | str]:
    """Fetch a single saved question set (candidate view, guidance hidden)."""
    url = f"{backend_url.rstrip('/')}/api/v1/questions/sets/{question_set_id}"
    try:
        response = httpx.get(url, timeout=timeout)
        if response.status_code >= 400:
            return False, f"Failed to load question set ({response.status_code})."
        return True, response.json()
    except Exception as exc:
        return False, str(exc)


def _render_question_set(question_set: dict[str, Any]) -> None:
    """Render candidate-visible questions without exposing internal evaluation guidance."""
    st.markdown(
        f"#### Generated Question Set — {question_set.get('target_role')} "
        f"({question_set.get('category')} | {question_set.get('difficulty')})"
    )
    meta_parts = [
        f"Questions: {question_set.get('generated_question_count', 0)}",
        f"Duration: {question_set.get('duration_minutes')} min",
    ]
    if question_set.get("latency_ms") is not None:
        meta_parts.append(f"Latency: {question_set['latency_ms']} ms")
    if question_set.get("total_tokens") is not None:
        meta_parts.append(f"Tokens: {question_set['total_tokens']}")
    st.caption(" | ".join(meta_parts))

    if question_set.get("distribution_rationale"):
        st.info(question_set["distribution_rationale"])

    for q in question_set.get("questions", []):
        st.markdown(
            f"**Q{q['order_index']}. [{q['category']} / {q['subcategory']} | "
            f"{q['difficulty']} | ~{q['estimated_time_minutes']} min]**"
        )
        st.write(q["question_text"])

        context_bits = [f"Source: {q['source_context']}"]
        if q.get("related_skill"):
            context_bits.append(f"Skill: {q['related_skill']}")
        if q.get("source_evidence"):
            context_bits.append(f"Evidence: {q['source_evidence']}")
        st.caption(" | ".join(context_bits))

        coding_spec = q.get("coding_spec")
        if coding_spec:
            with st.expander(f"Coding Problem Specification (Q{q['order_index']})", expanded=True):
                st.write(f"**Problem Statement:** {coding_spec.get('problem_statement')}")
                st.write(f"**Input / Output:** {coding_spec.get('input_output_spec')}")
                if coding_spec.get("constraints"):
                    st.write(f"**Constraints:** {'; '.join(coding_spec['constraints'])}")
                for idx, ex in enumerate(coding_spec.get("example_test_cases", []), start=1):
                    st.write(f"- **Example {idx}:** Input: `{ex.get('input')}` → Output: `{ex.get('output')}`")
                    if ex.get("explanation"):
                        st.caption(f"  {ex['explanation']}")
                if coding_spec.get("edge_cases"):
                    st.write(f"**Edge Cases:** {'; '.join(coding_spec['edge_cases'])}")
                if coding_spec.get("expected_concepts"):
                    st.write(f"**Expected Concepts:** {', '.join(coding_spec['expected_concepts'])}")


def render_question_panel(backend_url: str) -> None:
    """Render the Interview Preparation & Question Generation section."""
    st.divider()
    st.subheader("Interview Preparation — Question Generator (Phase 4)")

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
        st.info("Upload and analyze a PDF resume first to generate personalized interview questions.")
        return

    resume_options = {
        f"{r['original_filename']} ({r['page_count']}p) — {r['id'][:8]}": r["id"]
        for r in completed_resumes
    }
    selected_resume_label = st.selectbox(
        "Select Resume for Interview Prep",
        list(resume_options.keys()),
        key="qgen_resume_select",
    )
    selected_resume_id = resume_options[selected_resume_label]

    ok_jds, jds_or_err = fetch_jd_list(backend_url, resume_id=selected_resume_id)
    jd_options: dict[str, Optional[str]] = {"None (Resume-only interview)": None}
    if ok_jds and isinstance(jds_or_err, list):
        for j in jds_or_err:
            if j.get("processing_status") == "completed":
                label = f"{j['company_name']} — {j['job_title']} (Score: {j.get('match_score', 'N/A')}) [{j['id'][:8]}]"
                jd_options[label] = j["id"]

    selected_jd_label = st.selectbox(
        "Optional: Select Analyzed Job Description",
        list(jd_options.keys()),
        key="qgen_jd_select",
    )
    selected_jd_id = jd_options[selected_jd_label]

    target_role = st.text_input(
        "Target Job Role",
        placeholder="e.g., Python Backend Intern / GenAI Intern",
        key="qgen_target_role",
    )
    category = st.selectbox("Interview Category", INTERVIEW_CATEGORIES, key="qgen_category")
    difficulty = st.selectbox("Difficulty Level", DIFFICULTY_LEVELS, index=1, key="qgen_difficulty")
    question_count = st.number_input(
        "Number of Questions",
        min_value=1,
        max_value=20,
        value=5,
        step=1,
        key="qgen_count",
    )
    duration_minutes = st.number_input(
        "Interview Duration (minutes)",
        min_value=5,
        max_value=180,
        value=30,
        step=5,
        key="qgen_duration",
    )

    if st.button("Generate Interview Questions"):
        payload = {
            "resume_id": selected_resume_id,
            "jd_analysis_id": selected_jd_id,
            "target_role": target_role,
            "category": category,
            "difficulty": difficulty,
            "question_count": int(question_count),
            "duration_minutes": int(duration_minutes),
            "session_id": st.session_state["mocksarthi_session_id"],
        }
        with st.spinner("Generating personalized interview questions..."):
            ok, result = generate_questions_from_backend(backend_url, payload)
        if ok and isinstance(result, dict):
            st.session_state["active_question_set"] = result
            st.success(f"Generated {result.get('generated_question_count', 0)} question(s).")
        else:
            st.error(str(result))

    active_set: Optional[dict[str, Any]] = st.session_state.get("active_question_set")
    if active_set and active_set.get("generation_status") == "completed":
        _render_question_set(active_set)

    st.markdown("#### Saved Question Sets")
    ok_sets, sets_or_err = fetch_question_sets(backend_url)
    if ok_sets and isinstance(sets_or_err, list) and sets_or_err:
        set_options = {
            f"{s['target_role']} | {s['category']} ({s['difficulty']}, {s['generated_question_count']}q) [{s['id'][:8]}]": s["id"]
            for s in sets_or_err
        }
        selected_set_label = st.selectbox(
            "Select a saved question set to review",
            list(set_options.keys()),
            key="qgen_saved_select",
        )
        if st.button("Load Selected Question Set"):
            ok_detail, detail_or_err = fetch_question_set_detail(backend_url, set_options[selected_set_label])
            if ok_detail and isinstance(detail_or_err, dict):
                st.session_state["active_question_set"] = detail_or_err
                st.rerun()
            else:
                st.error(str(detail_or_err))
    else:
        st.caption("No question sets generated yet.")
