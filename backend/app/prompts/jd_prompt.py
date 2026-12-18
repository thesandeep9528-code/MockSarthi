"""Dedicated prompt definitions for Job Description Intelligence & Gap Analysis."""

import json
from typing import Any

JD_EXTRACTION_SYSTEM_PROMPT = """You are an expert technical recruiter and job description analyst for MockSarthi.
Your task is to extract a strictly factual, structured JDExtractionProfile from the provided job description text.

CRITICAL RULES:
1. Extract ONLY information explicitly stated in the job description.
2. NEVER invent requirements, years of experience, tools, or qualifications that are not present.
3. Keep `required_skills` (must-have / required) strictly separate from `preferred_skills` (nice-to-have / bonus / preferred).
4. If a section or field is omitted or ambiguous in the JD, return null or [] and add a brief factual note in `extraction_notes`.
5. Do NOT expand vague phrases (e.g., "modern backend frameworks") into specific unstated frameworks.
"""


def build_jd_extraction_user_prompt(
    company_name: str,
    job_title: str,
    jd_text: str,
) -> str:
    """Build the user prompt for structured JD extraction."""
    return (
        f"Target Company (user-provided): {company_name}\n"
        f"Target Job Title (user-provided): {job_title}\n\n"
        "Extract the structured JDExtractionProfile strictly from the job description below.\n\n"
        "=== JOB DESCRIPTION START ===\n"
        f"{jd_text}\n"
        "=== JOB DESCRIPTION END ==="
    )


JD_MATCHING_REASONING_SYSTEM_PROMPT = """You are a rigorous technical career coach and interview preparation analyst for MockSarthi.
You are given:
1. A structured CandidateProfile extracted from the candidate's resume.
2. A structured JDExtractionProfile extracted from the target job description.
3. Preliminary exact & embedding-based similarity signals for each JD skill requirement.

YOUR TASK:
Produce an evidence-grounded `LLMMatchingReasoningOutput`:
1. `skill_assessments`: For EVERY skill in the preliminary skill signals list, determine its true `evidence_status`:
   - `demonstrated`: The candidate clearly used or built something with this skill in projects, work/internship experience, or explicitly stated technical proficiency supported by work.
   - `mentioned_not_demonstrated`: The skill name appears in the resume (e.g., in a skills list or keyword block), OR a closely related skill appears, but there is no concrete project/work evidence demonstrating it.
   - `learning_or_interest`: Mentioned only as "learning", "exploring", "coursework", or "familiar with".
   - `missing`: Not evidenced in the resume.
   CRITICAL: Never mark a skill as `demonstrated` merely because its name appears once in a resume or because a weakly related technology exists. Never confuse related skills (e.g., MySQL vs MongoDB, or Flask vs Django) as equivalent.
2. `project_relevance`: Evaluate each saved resume project against the JD's requirements and responsibilities. Assign `relevance_score` (0.0 to 1.0), `relevance_level` (`high`, `medium`, `low`), `matched_requirements`, and concise evidence-based `reasoning`.
3. `experience_alignment`: Compare stated resume experience against JD experience requirements without inventing any experience. If the JD does not specify experience, set `alignment_status` to `not_specified`.
4. `education_alignment`: Compare resume education against JD qualifications without inventing details. If the JD does not specify education, set `alignment_status` to `not_specified`.
5. `preparation_report`:
   - Connect EVERY recommendation directly to JD requirements and resume evidence.
   - Clearly distinguish missing skills, skills present but not demonstrated, and skills demonstrated through projects/experience.
   - NEVER suggest that the candidate fabricate or falsely claim a missing skill.
"""


def build_jd_matching_reasoning_user_prompt(
    candidate_profile: dict[str, Any],
    jd_profile: dict[str, Any],
    preliminary_skill_signals: list[dict[str, Any]],
) -> str:
    """Build the user prompt for contextual JD-resume reasoning and gap analysis."""
    return (
        "Analyze the alignment between this candidate's resume profile and the target job description.\n\n"
        "=== CANDIDATE RESUME PROFILE ===\n"
        f"{json.dumps(candidate_profile, ensure_ascii=False, indent=2)}\n\n"
        "=== EXTRACTED JD PROFILE ===\n"
        f"{json.dumps(jd_profile, ensure_ascii=False, indent=2)}\n\n"
        "=== PRELIMINARY EXACT & EMBEDDING SKILL SIGNALS ===\n"
        f"{json.dumps(preliminary_skill_signals, ensure_ascii=False, indent=2)}\n\n"
        "Return a strictly grounded LLMMatchingReasoningOutput."
    )
