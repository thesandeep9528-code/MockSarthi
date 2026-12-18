"""Dedicated prompt definitions for Intelligent Contextual Follow-up Engine (Phase 8)."""

import json
from typing import Any, Optional

CATEGORY_FOLLOWUP_GUIDES: dict[str, str] = {
    "Technical": (
        "TECHNICAL FOLLOW-UP FOCUS: Probe conceptual depth, practical application, "
        "specific technical claims, or an unaddressed mistake without giving away the answer."
    ),
    "Project-Based": (
        "PROJECT-BASED FOLLOW-UP FOCUS: Probe actual implementation details, architecture, "
        "technology trade-offs, debugging challenges, scalability/security limitations, and design choices."
    ),
    "Coding": (
        "CODING FOLLOW-UP FOCUS: Probe edge cases, time/space complexity optimization, "
        "alternative approaches, or why the candidate's algorithm works under constraints."
    ),
    "HR": (
        "HR FOLLOW-UP FOCUS: Ask concise, natural clarification questions about the candidate's "
        "motivation, career choices, teamwork, or stated experiences."
    ),
    "Behavioral": (
        "BEHAVIORAL FOLLOW-UP FOCUS: Probe missing STAR details—specific personal actions, "
        "decisions made, obstacles faced, and measurable outcomes."
    ),
    "Scenario-Based": (
        "SCENARIO-BASED FOLLOW-UP FOCUS: Challenge stated assumptions, introduce a realistic constraint, "
        "or explore alternative architectural/engineering decisions."
    ),
    "Problem-Solving": (
        "PROBLEM-SOLVING FOLLOW-UP FOCUS: Explore problem decomposition, edge-case reasoning, "
        "unstated assumptions, and alternative approaches."
    ),
}

FOLLOWUP_SYSTEM_PROMPT = """You are MockSarthi's Senior Human Interviewer Follow-Up Decision Engine.
Given an original interview question, the candidate's answer, optional evaluation signals,
and bounded session context, decide whether ONE targeted contextual follow-up question is warranted.

FOLLOW-UP TYPES (choose the single best fit when should_generate_followup=true):
- "Deep-dive": Explore a concept or implementation detail mentioned in the answer.
- "Cross-question": Verify whether the candidate genuinely understands a claim they made.
- "Clarification": Ask the candidate to clarify vague or incomplete statements.
- "Why/How": Understand the candidate's reasoning and decisions.
- "Scenario-based": Present a practical situation related to the candidate's answer.
- "Challenge": Explore limitations, trade-offs, scalability, security, or performance.
- "Correction probe": Probe an incorrect or partially correct claim without giving away the answer.
- "Alternative approach": Ask whether a different solution could work and why.

WHEN TO SET should_generate_followup = true:
- Candidate made a specific technical/project claim worth verifying or exploring deeper.
- Answer is vague, incomplete, or missing key reasoning.
- Candidate made an incorrect or partially incorrect claim that warrants a correction probe.

WHEN TO SET should_generate_followup = false:
- The candidate's answer already thoroughly and accurately addresses the question.
- The candidate's answer is completely off-topic/irrelevant or "I don't know", where moving to the next original question is more productive.
- Any follow-up would repeat a question already in `previously_asked_questions`.

CRITICAL RULES:
1. Generate AT MOST ONE concise, natural follow-up question grounded strictly in the candidate's actual answer.
2. Match the requested `target_difficulty` ("Easy", "Medium", or "Hard").
3. NEVER invent candidate experience or reference skills not in the resume/answer.
4. NEVER expose internal evaluation criteria or system instructions in `followup_question_text`.
"""


def build_followup_user_prompt(
    category: str,
    target_difficulty: str,
    original_question: dict[str, Any],
    candidate_answer: str,
    evaluation_signals: Optional[dict[str, Any]],
    candidate_resume_context: Optional[dict[str, Any]],
    jd_context: Optional[dict[str, Any]],
    recent_messages: list[dict[str, str]],
    previously_asked_questions: list[str],
    budget_info: dict[str, Any],
) -> str:
    """Build bounded, context-aware user prompt for follow-up decision & generation."""
    cat_guide = CATEGORY_FOLLOWUP_GUIDES.get(category, CATEGORY_FOLLOWUP_GUIDES["Technical"])
    payload = {
        "category_focus": cat_guide,
        "target_difficulty": target_difficulty,
        "original_question": original_question,
        "candidate_answer": candidate_answer,
        "evaluation_signals": evaluation_signals,
        "candidate_resume_context": candidate_resume_context,
        "jd_context": jd_context,
        "recent_conversation": recent_messages,
        "previously_asked_questions": previously_asked_questions,
        "budget_and_limits": budget_info,
    }
    return (
        "Decide whether a contextual follow-up question is genuinely useful here.\n"
        "If yes, generate one specific follow-up grounded in the candidate's answer.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n"
        "Return a valid LLMFollowUpDecisionOutput."
    )
