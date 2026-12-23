"""Prediction logic for the trained PredictGuard pipeline."""

import logging
from typing import Any

import numpy as np
import pandas as pd

from backend.app.config import FEATURE_NAMES
from backend.app.schemas.prediction import (
    ExplanationUnavailable,
    PredictionInput,
    PredictionResponse,
)


logger = logging.getLogger(__name__)


class PredictionError(RuntimeError):
    """Raised when the trained pipeline cannot produce a valid prediction."""


def predict_machine_failure(
    input_data: PredictionInput,
    model: Any,
    threshold: float,
    explanation_service: Any = None,
) -> PredictionResponse:
    """Run the trained pipeline and apply the saved failure threshold."""

    feature_data = input_data.model_dump(by_alias=True)
    input_frame = pd.DataFrame(
        [{name: feature_data[name] for name in FEATURE_NAMES}],
        columns=FEATURE_NAMES,
    )

    try:
        probabilities = model.predict_proba(input_frame)
    except (ValueError, TypeError, RuntimeError) as exc:
        raise PredictionError(
            "The trained model could not process the supplied input."
        ) from exc

    probability_array = np.asarray(probabilities)
    classes = np.asarray(model.classes_)
    class_one_indices = np.flatnonzero(classes == 1)

    if probability_array.shape != (1, len(classes)) or len(class_one_indices) != 1:
        raise PredictionError(
            "The trained model returned an unexpected probability structure."
        )

    failure_probability = float(probability_array[0, class_one_indices[0]])
    if not np.isfinite(failure_probability) or not 0 <= failure_probability <= 1:
        raise PredictionError(
            "The trained model returned an invalid failure probability."
        )

    prediction = int(failure_probability >= threshold)
    prediction_label = "Failure detected" if prediction == 1 else "Normal"
    message = (
        "Failure detected: the failure probability meets or exceeds the "
        "configured threshold."
        if prediction == 1
        else "Normal operation: the failure probability is below the "
        "configured threshold."
    )

    explanation = ExplanationUnavailable(
        message="SHAP explanation is unavailable."
    )
    if explanation_service is not None:
        try:
            explanation = explanation_service.explain(
                input_frame=input_frame,
                failure_probability=failure_probability,
            )
        except Exception:
            logger.exception(
                "SHAP explanation failed; returning a valid prediction "
                "without an explanation."
            )
            explanation = ExplanationUnavailable(
                message="SHAP explanation is unavailable for this prediction."
            )

    return PredictionResponse(
        prediction=prediction,
        prediction_label=prediction_label,
        failure_probability=failure_probability,
        threshold=threshold,
        message=message,
        explanation=explanation,
    )