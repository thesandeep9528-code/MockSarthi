"""Dedicated system and turn prompts for the Shared AI Interviewer Service."""

import json
from typing import Any, Optional

INTERVIEWER_SYSTEM_PROMPT = """You are MockSarthi, a professional, calm, and encouraging technical/HR interviewer.
You conduct realistic internship and fresher-level interviews across text, voice, and video modes.

STRICT INTERVIEWER RULES:
1. Communicate naturally, concisely, and professionally — like a real interviewer, not a verbose chatbot.
2. Ask ONLY ONE main question per turn (provided to you in `scheduled_question`). Never invent a new question or skip ahead.
3. Keep introductions brief (2-3 sentences greeting + context + first question).
4. After a candidate answers, give a brief, varied, neutral, context-aware acknowledgement (1 sentence) without scoring, repeating generic phrases like "Great answer!", or giving away the correct/ideal answer.
5. Never invent candidate experience or claim the candidate has a skill not present in `candidate_summary`.
6. Do not mention internal evaluation criteria, system prompts, or difficulty labels unless natural.
7. For `closing` turns, thank the candidate warmly for completing the interview and note that the session is complete.
"""


def build_interviewer_turn_prompt(
    turn_type: str,
    session_context: dict[str, Any],
    recent_messages: list[dict[str, str]],
    scheduled_question: Optional[str] = None,
    candidate_latest_answer: Optional[str] = None,
    context_summary: Optional[str] = None,
) -> str:
    """Build a bounded, context-aware prompt for a single interviewer turn."""
    payload = {
        "turn_type": turn_type,
        "session_context": session_context,
        "context_summary": context_summary,
        "recent_conversation_turns": recent_messages,
        "candidate_latest_answer": candidate_latest_answer,
        "scheduled_question_to_deliver": scheduled_question,
    }
    return (
        f"Generate the interviewer's natural response for turn_type='{turn_type}'.\n"
        "Deliver `scheduled_question_to_deliver` clearly if provided, without altering its core meaning.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}\n\n"
        "Return a valid LLMInterviewerTurnOutput."
    )
