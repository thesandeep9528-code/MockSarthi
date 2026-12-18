"""Question-type-specific evaluation weights and deterministic score calculation."""

from backend.app.core.exceptions import EvaluationValidationError
from backend.app.schemas.evaluation import CategoryWeights, DimensionScores

# All category weights are validated to sum strictly to 100.0.
CATEGORY_WEIGHT_PROFILES: dict[str, CategoryWeights] = {
    "Technical": CategoryWeights(
        technical_accuracy=35.0,
        conceptual_understanding=30.0,
        problem_solving_and_reasoning=15.0,
        completeness=10.0,
        communication_clarity=10.0,
    ),
    "Coding": CategoryWeights(
        technical_accuracy=35.0,
        conceptual_understanding=15.0,
        problem_solving_and_reasoning=30.0,
        completeness=15.0,
        communication_clarity=5.0,
    ),
    "Project-Based": CategoryWeights(
        technical_accuracy=20.0,
        conceptual_understanding=25.0,
        problem_solving_and_reasoning=25.0,
        completeness=15.0,
        communication_clarity=15.0,
    ),
    "HR": CategoryWeights(
        technical_accuracy=5.0,
        conceptual_understanding=15.0,
        problem_solving_and_reasoning=15.0,
        completeness=30.0,
        communication_clarity=35.0,
    ),
    "Behavioral": CategoryWeights(
        technical_accuracy=5.0,
        conceptual_understanding=15.0,
        problem_solving_and_reasoning=20.0,
        completeness=30.0,
        communication_clarity=30.0,
    ),
    "Scenario-Based": CategoryWeights(
        technical_accuracy=20.0,
        conceptual_understanding=20.0,
        problem_solving_and_reasoning=35.0,
        completeness=15.0,
        communication_clarity=10.0,
    ),
    "Problem-Solving": CategoryWeights(
        technical_accuracy=20.0,
        conceptual_understanding=20.0,
        problem_solving_and_reasoning=35.0,
        completeness=15.0,
        communication_clarity=10.0,
    ),
}


def validate_weights(weights: dict[str, float]) -> CategoryWeights:
    """Validate a custom weight dictionary sums to 100.0."""
    try:
        return CategoryWeights.model_validate(weights)
    except Exception as exc:
        raise EvaluationValidationError(f"Invalid evaluation weights: {exc}") from exc


def get_category_weights(category: str) -> CategoryWeights:
    """Return the validated weight profile for the given question category."""
    return CATEGORY_WEIGHT_PROFILES.get(category, CATEGORY_WEIGHT_PROFILES["Technical"])


def calculate_weighted_score(
    dimension_scores: DimensionScores,
    weights: CategoryWeights,
) -> float:
    """Deterministically compute the 0-100 overall score from dimension scores and weights."""
    raw = (
        dimension_scores.technical_accuracy * weights.technical_accuracy
        + dimension_scores.conceptual_understanding * weights.conceptual_understanding
        + dimension_scores.problem_solving_and_reasoning * weights.problem_solving_and_reasoning
        + dimension_scores.completeness * weights.completeness
        + dimension_scores.communication_clarity * weights.communication_clarity
    ) / 100.0
    clamped = max(0.0, min(100.0, raw))
    return round(clamped, 2)
