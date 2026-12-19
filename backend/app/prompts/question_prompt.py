"""Category-specific prompt definitions for Intelligent Interview Question Generation."""

import json
from typing import Any

CATEGORY_PROMPT_GUIDES: dict[str, str] = {
    "Technical": """CATEGORY FOCUS — TECHNICAL INTERVIEW:
- Cover core technical skills evidenced in the resume and/or required by the JD (e.g., Python, SQL, DBMS, OOP, Data Structures & Algorithms, GenAI, ML fundamentals, APIs/backend).
- Mix conceptual, practical implementation, debugging, and applied scenario questions across cognitive levels (Understanding, Applying, Analyzing, Evaluating).
- Avoid pure textbook definitions; ask *why*, *how*, trade-offs, and failure modes.""",
    "Project-Based": """CATEGORY FOCUS — PROJECT-BASED INTERVIEW:
- Ground EVERY question directly in the candidate's actual saved resume projects (use real project names, technologies, and stated contributions).
- Probe architecture and workflow, why specific technologies were chosen over alternatives, technical trade-offs, debugging challenges, limitations, scalability, security, performance, and real-world deployment.
- If a JD is also provided, connect the candidate's project decisions to the JD's target requirements.""",
    "Coding": """CATEGORY FOCUS — CODING INTERVIEW:
- Generate realistic internship/fresher-level DSA, problem-solving, code understanding, or debugging problems aligned with the target role and difficulty.
- EVERY coding question MUST populate `coding_spec` completely:
  - `problem_statement` (clear, unambiguous specification)
  - `input_output_spec` (exact input/output format)
  - `constraints` (non-empty list of bounds, e.g., 1 <= n <= 10^5)
  - `example_test_cases` (at least 2 concrete input/output examples with explanations)
  - `edge_cases` (non-empty list of tricky edge cases)
  - `expected_concepts` (data structures/algorithms & time/space complexity expectations)
- Never generate vague or underspecified coding problems.""",
    "Problem-Solving": """CATEGORY FOCUS — PROBLEM-SOLVING INTERVIEW:
- Focus on logical reasoning, analytical thinking, structured decomposition, estimation/debugging approaches, and practical engineering problem-solving.
- Ask approach-based and situational questions that reveal how the candidate breaks down unfamiliar problems.""",
    "HR": """CATEGORY FOCUS — HR INTERVIEW:
- Focus on self-introduction, strengths and weaknesses grounded in real experiences, career goals, motivation for the target role/company, teamwork, and internship/fresher expectations.
- Keep questions professional, realistic, and tailored to an internship or fresher candidate.""",
    "Behavioral": """CATEGORY FOCUS — BEHAVIORAL INTERVIEW:
- Focus on conflict management, leadership/ownership, failure and learning, team collaboration, decision-making under ambiguity, and handling deadlines/pressure.
- Frame questions to elicit concrete past examples and set STAR-oriented (Situation, Task, Action, Result) `evaluation_criteria` in `interviewer_guidance`.""",
    "Scenario-Based": """CATEGORY FOCUS — SCENARIO-BASED INTERVIEW:
- Generate realistic workplace and technical production/team scenarios tailored to the target job role and difficulty.
- At Hard difficulty, scenarios must involve genuine architectural trade-offs, incident debugging, data/API bottlenecks, or conflicting constraints—never trivial questions labeled as Hard.""",
    "Mixed": """CATEGORY FOCUS — MIXED INTERVIEW:
- Generate a balanced, realistic internship/fresher interview mix combining Technical, Project-Based, Problem-Solving, and Behavioral/HR questions tailored to the candidate's resume and target role.
- Set each question's `subcategory` clearly (e.g., Python, Project Architecture, Behavioral, Problem-Solving) so category-wise evaluation and adaptive difficulty work accurately.""",
}

DIFFICULTY_CALIBRATION_GUIDES: dict[str, str] = {
    "Easy": (
        "DIFFICULTY — EASY: Focus on fundamentals, core concepts, straightforward practical applications, "
        "and simple examples appropriate for early-stage internship screening."
    ),
    "Medium": (
        "DIFFICULTY — MEDIUM: Focus on practical implementation, debugging, comparisons between approaches, "
        "edge-case awareness, and solid conceptual depth."
    ),
    "Hard": (
        "DIFFICULTY — HARD: Focus on complex real-world scenarios, architectural trade-offs, optimization, "
        "concurrency/scaling/failure modes, and deep technical reasoning. Do NOT label simple questions as Hard."
    ),
    "Adaptive": (
        "DIFFICULTY — ADAPTIVE (Initial Baseline = Medium): Generate a balanced baseline set at Medium "
        "difficulty while populating `adaptive_metadata` (tier 2, plus `step_up_hint` and `step_down_hint`) "
        "for future Phase 5 adaptive interview progression."
    ),
}

BASE_QUESTION_GENERATION_RULES = """CRITICAL HALLUCINATION & QUALITY RULES:
1. NEVER invent candidate projects, companies, or unsupported skills.
2. When `source_context` is `"resume"`, cite actual resume project names, skills, or experience in `source_evidence`.
3. When `source_context` is `"jd"`, cite actual JD requirements in `source_evidence`.
4. Do NOT claim any question is an actual leaked question from a specific company's interview.
5. Every question in the set MUST be distinct in topic/angle — no superficial rewording of the same question.
6. Ensure `estimated_time_minutes` across questions sums reasonably near the requested interview duration.
7. Keep `interviewer_guidance` concise and actionable (2-3 crisp criteria, 1-2 follow-up suggestions, brief adaptive hints). Set `coding_spec` to `null` for all non-Coding categories.
"""


def build_question_generation_prompts(
    category: str,
    difficulty: str,
    target_role: str,
    question_count: int,
    duration_minutes: int,
    candidate_context: dict[str, Any],
    jd_context: dict[str, Any] | None,
    distribution_plan: dict[str, Any],
    personalization_context: dict[str, Any] | None = None,
) -> tuple[str, str]:
    """Return (system_prompt, user_prompt) tailored to the selected category and difficulty."""
    category_guide = CATEGORY_PROMPT_GUIDES[category]
    difficulty_guide = DIFFICULTY_CALIBRATION_GUIDES[difficulty]

    system_prompt = (
        "You are MockSarthi's Senior Technical Interviewer & Question Architect.\n"
        "Generate a structured, realistic, personalized set of internship/fresher-level interview questions.\n\n"
        f"{category_guide}\n\n"
        f"{difficulty_guide}\n\n"
        f"{BASE_QUESTION_GENERATION_RULES}"
    )

    user_payload = {
        "target_role": target_role,
        "category": category,
        "requested_difficulty": difficulty,
        "question_count": question_count,
        "duration_minutes": duration_minutes,
        "distribution_plan": distribution_plan,
        "candidate_resume_context": candidate_context,
        "job_description_context": jd_context,
    }
    if personalization_context:
        user_payload["personalization_context"] = personalization_context

    user_prompt = (
        f"Generate exactly {question_count} unique, high-quality {category} interview question(s) "
        f"for the role '{target_role}' ({duration_minutes} minutes total).\n\n"
        "Use the structured context below:\n"
        f"{json.dumps(user_payload, ensure_ascii=False, indent=2)}\n\n"
        "Return a valid LLMQuestionSetOutput."
    )
    return system_prompt, user_prompt
