"""Convert ORM prediction records into API schemas."""

from backend.app.models.prediction import PredictionRecord
from backend.app.schemas.prediction import (
    ExplanationResponse,
    ExplanationUnavailable,
    FeatureContribution,
    PredictionHistoryResponse,
)


def prediction_to_history(
    record: PredictionRecord,
) -> PredictionHistoryResponse:
    """Build a complete history response from a database record."""

    if record.explanation_available:
        explanation = ExplanationResponse(
            base_value=record.explanation_base_value,
            explained_value=record.explanation_explained_value,
            features=[
                FeatureContribution(
                    feature=item.feature,
                    value=(
                        item.value_float
                        if item.value_float is not None
                        else item.value_text
                    ),
                    shap_value=item.shap_value,
                    impact=item.impact,
                )
                for item in record.contributions
            ],
        )
    else:
        explanation = ExplanationUnavailable(
            message=record.explanation_message
            or "SHAP explanation is unavailable."
        )

    return PredictionHistoryResponse(
        prediction_id=record.id,
        created_at=record.created_at,
        machine_type=record.machine_type,
        air_temperature_k=record.air_temperature_k,
        process_temperature_k=record.process_temperature_k,
        rotational_speed_rpm=record.rotational_speed_rpm,
        torque_nm=record.torque_nm,
        tool_wear_min=record.tool_wear_min,
        prediction=record.prediction,
        prediction_label=record.prediction_label,
        failure_probability=record.failure_probability,
        threshold=record.threshold,
        message=record.message,
        explanation=explanation,
    )
