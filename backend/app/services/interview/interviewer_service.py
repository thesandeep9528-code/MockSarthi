"""AI Interviewer Service: natural, transport-independent LLM interviewer turns."""

import time
from typing import Any, Optional

import openai
from openai import OpenAI
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, LLMServiceError
from backend.app.core.logging import get_logger
from backend.app.prompts.interviewer_prompt import (
    INTERVIEWER_SYSTEM_PROMPT,
    build_interviewer_turn_prompt,
)
from backend.app.schemas.interview import LLMInterviewerTurnOutput

logger = get_logger("services.interview.interviewer")


def generate_interviewer_turn(
    turn_type: str,
    session_context: dict[str, Any],
    recent_messages: list[dict[str, str]],
    settings: Settings,
    scheduled_question: Optional[str] = None,
    candidate_latest_answer: Optional[str] = None,
    context_summary: Optional[str] = None,
    openai_client: Optional[OpenAI] = None,
) -> tuple[LLMInterviewerTurnOutput, Optional[int], float]:
    """Generate a natural interviewer turn via OpenAI with retry, token, and latency tracking."""
    if openai_client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to run interviews."
            )
        openai_client = OpenAI(api_key=settings.openai_api_key)

    user_prompt = build_interviewer_turn_prompt(
        turn_type=turn_type,
        session_context=session_context,
        recent_messages=recent_messages,
        scheduled_question=scheduled_question,
        candidate_latest_answer=candidate_latest_answer,
        context_summary=context_summary,
    )

    start_time = time.perf_counter()
    completion = None

    for attempt in range(2):
        try:
            completion = openai_client.chat.completions.parse(
                model=settings.openai_model,
                temperature=0.3,
                max_tokens=min(settings.openai_max_tokens, 1024),
                messages=[
                    {"role": "system", "content": INTERVIEWER_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=LLMInterviewerTurnOutput,
            )
            break
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            logger.warning("Transient OpenAI error in interviewer turn (attempt %d): %s", attempt + 1, exc.__class__.__name__)
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise LLMServiceError(
                "Unable to reach OpenAI API for interviewer response. Please retry.",
                status_code=503,
            ) from exc
        except openai.RateLimitError as exc:
            logger.warning("OpenAI rate limit error in interviewer turn.")
            raise LLMServiceError(
                "OpenAI rate limit exceeded. Please wait a moment and try again.",
                status_code=429,
            ) from exc
        except openai.AuthenticationError as exc:
            logger.error("OpenAI authentication error in interviewer turn.")
            raise LLMServiceError(
                "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
                status_code=401,
            ) from exc
        except openai.LengthFinishReasonError as exc:
            logger.warning("Interviewer turn hit max_tokens limit.")
            raise LLMServiceError(
                "Interviewer response was truncated by token limit.",
                status_code=502,
            ) from exc
        except openai.APIStatusError as exc:
            logger.error("OpenAI API status error (%s) in interviewer turn.", exc.status_code)
            raise LLMServiceError(
                f"OpenAI API returned an error (status {exc.status_code}).",
                status_code=502,
            ) from exc
        except Exception as exc:
            logger.error("Unexpected OpenAI error in interviewer turn: %s", exc.__class__.__name__)
            raise LLMServiceError(
                "Unexpected error generating interviewer response.",
                status_code=502,
            ) from exc

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    if completion is None or not completion.choices:
        raise LLMServiceError("The AI interviewer returned an empty response.", status_code=502)

    choice = completion.choices[0]
    message = choice.message
    if getattr(message, "refusal", None):
        raise LLMServiceError("The AI interviewer refused to respond to this turn.", status_code=422)

    parsed = getattr(message, "parsed", None)
    if parsed is None:
        raise LLMServiceError("The AI interviewer returned an incomplete structured response.", status_code=502)

    try:
        validated = LLMInterviewerTurnOutput.model_validate(parsed)
    except ValidationError as exc:
        logger.error("Interviewer output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError("Interviewer response failed schema validation.", status_code=502) from exc

    usage = getattr(completion, "usage", None)
    total_tokens = getattr(usage, "total_tokens", None) if usage else None
    return validated, total_tokens, latency_ms
