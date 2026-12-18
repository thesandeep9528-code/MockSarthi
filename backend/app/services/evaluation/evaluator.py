"""OpenAI structured answer evaluator with bounded retry, token, and latency tracking."""

import time
from typing import Any, Optional, Type

import openai
from openai import OpenAI
from pydantic import ValidationError

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, LLMServiceError
from backend.app.core.logging import get_logger
from backend.app.prompts.evaluation_prompt import build_evaluation_prompts
from backend.app.schemas.evaluation import (
    BaseLLMEvaluationOutput,
    BehavioralLLMEvaluationOutput,
    CodingLLMEvaluationOutput,
    DimensionScores,
    EvaluationFeedback,
)

logger = get_logger("services.evaluation.evaluator")


def _select_schema_for_category(category: str) -> Type[BaseLLMEvaluationOutput]:
    if category == "Coding":
        return CodingLLMEvaluationOutput
    if category == "Behavioral":
        return BehavioralLLMEvaluationOutput
    return BaseLLMEvaluationOutput


def evaluate_answer_with_openai(
    question_category: str,
    question_text: str,
    question_subcategory: str,
    question_difficulty: str,
    question_type: str,
    candidate_answer: str,
    hidden_criteria: list[str],
    interview_objective: Optional[str],
    settings: Settings,
    coding_spec: Optional[dict[str, Any]] = None,
    candidate_resume_context: Optional[dict[str, Any]] = None,
    recent_conversation_context: Optional[list[dict[str, str]]] = None,
    openai_client: Optional[OpenAI] = None,
) -> tuple[DimensionScores, str, EvaluationFeedback, dict[str, Optional[int]], float, str]:
    """Call OpenAI structured output to evaluate an answer.

    Returns (dimension_scores, confidence, feedback, token_usage, latency_ms, model_name).
    """
    model_name = settings.evaluation_model or settings.openai_model

    if openai_client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to evaluate answers."
            )
        openai_client = OpenAI(api_key=settings.openai_api_key)

    response_schema = _select_schema_for_category(question_category)
    system_prompt, user_prompt = build_evaluation_prompts(
        question_category=question_category,
        question_text=question_text,
        question_subcategory=question_subcategory,
        question_difficulty=question_difficulty,
        question_type=question_type,
        candidate_answer=candidate_answer,
        hidden_criteria=hidden_criteria,
        interview_objective=interview_objective,
        coding_spec=coding_spec,
        candidate_resume_context=candidate_resume_context,
        recent_conversation_context=recent_conversation_context,
    )

    start_time = time.perf_counter()
    completion = None

    for attempt in range(2):
        try:
            completion = openai_client.chat.completions.parse(
                model=model_name,
                temperature=settings.evaluation_temperature,
                max_tokens=settings.evaluation_max_tokens,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                response_format=response_schema,
            )
            break
        except (openai.APIConnectionError, openai.APITimeoutError) as exc:
            logger.warning(
                "Transient OpenAI error during evaluation (attempt %d): %s",
                attempt + 1,
                exc.__class__.__name__,
            )
            if attempt == 0:
                time.sleep(0.5)
                continue
            raise LLMServiceError(
                "Unable to reach OpenAI API for answer evaluation. Please retry.",
                status_code=503,
            ) from exc
        except openai.RateLimitError as exc:
            logger.warning("OpenAI rate limit error during answer evaluation.")
            raise LLMServiceError(
                "OpenAI rate limit exceeded during evaluation. Please wait and retry.",
                status_code=429,
            ) from exc
        except openai.AuthenticationError as exc:
            logger.error("OpenAI authentication error during answer evaluation.")
            raise LLMServiceError(
                "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
                status_code=401,
            ) from exc
        except openai.LengthFinishReasonError as exc:
            logger.warning("Answer evaluation response hit max_tokens limit.")
            raise LLMServiceError(
                "Answer evaluation was truncated by token limit.",
                status_code=502,
            ) from exc
        except openai.APIStatusError as exc:
            logger.error("OpenAI API status error (%s) during evaluation.", exc.status_code)
            raise LLMServiceError(
                f"OpenAI API returned an error (status {exc.status_code}).",
                status_code=502,
            ) from exc
        except Exception as exc:
            logger.error("Unexpected OpenAI error during evaluation: %s", exc.__class__.__name__)
            raise LLMServiceError(
                "Unexpected error while evaluating candidate answer.",
                status_code=502,
            ) from exc

    latency_ms = round((time.perf_counter() - start_time) * 1000.0, 2)

    if completion is None or not completion.choices:
        raise LLMServiceError("The AI evaluator returned an empty response.", status_code=502)

    choice = completion.choices[0]
    message = choice.message
    if getattr(message, "refusal", None):
        raise LLMServiceError("The AI evaluator refused to evaluate this answer.", status_code=422)
    if choice.finish_reason == "length":
        raise LLMServiceError(
            "Answer evaluation was truncated by token limit.",
            status_code=502,
        )

    parsed = getattr(message, "parsed", None)
    if parsed is None:
        raise LLMServiceError(
            "The AI evaluator returned an incomplete or malformed structured response.",
            status_code=502,
        )

    try:
        validated = response_schema.model_validate(parsed)
    except ValidationError as exc:
        logger.error("Evaluation output failed Pydantic validation: %d error(s)", exc.error_count())
        raise LLMServiceError(
            "Evaluation output failed schema validation.",
            status_code=502,
        ) from exc

    coding_details = (
        validated.coding_details if isinstance(validated, CodingLLMEvaluationOutput) else None
    )
    behavioral_star = (
        validated.behavioral_star if isinstance(validated, BehavioralLLMEvaluationOutput) else None
    )

    feedback = EvaluationFeedback(
        summary=validated.summary,
        strengths=validated.strengths,
        incorrect_statements=validated.incorrect_statements,
        missing_concepts=validated.missing_concepts,
        explanations_of_gaps=validated.explanations_of_gaps,
        improvement_suggestions=validated.improvement_suggestions,
        expected_answer_points=validated.expected_answer_points,
        ideal_answer=validated.ideal_answer,
        evidence_and_reasoning=validated.evidence_and_reasoning,
        limitations=validated.limitations,
        coding_details=coding_details,
        behavioral_star=behavioral_star,
    )

    usage = getattr(completion, "usage", None)
    token_usage = {
        "prompt_tokens": getattr(usage, "prompt_tokens", None) if usage else None,
        "completion_tokens": getattr(usage, "completion_tokens", None) if usage else None,
        "total_tokens": getattr(usage, "total_tokens", None) if usage else None,
    }

    return (
        validated.dimension_scores,
        validated.evaluation_confidence,
        feedback,
        token_usage,
        latency_ms,
        model_name,
    )
