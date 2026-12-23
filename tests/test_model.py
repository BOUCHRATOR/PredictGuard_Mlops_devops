"""Tests for artifact loading and prediction behavior."""

import math

import pytest

from backend.app.schemas.prediction import PredictionInput
from backend.app.services.explanation_service import ExplanationError
from backend.app.services.prediction_service import predict_machine_failure
from backend.app.utils.model_loader import load_model_artifacts


@pytest.fixture(scope="module")
def artifacts():
    return load_model_artifacts()


def test_model_and_threshold_artifacts_load(artifacts):
    assert artifacts.model is not None
    assert callable(artifacts.model.predict_proba)
    assert artifacts.threshold == pytest.approx(0.3)


def test_prediction_output_is_binary_and_probability_is_valid(artifacts):
    input_data = PredictionInput(
        **{
            "Type": "L",
            "Air temperature [K]": 298.1,
            "Process temperature [K]": 308.6,
            "Rotational speed [rpm]": 1551,
            "Torque [Nm]": 42.8,
            "Tool wear [min]": 0,
        }
    )

    response = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
    )

    assert response.prediction in (0, 1)
    assert 0 <= response.failure_probability <= 1


def test_shap_explanation_is_coherent(artifacts):
    input_data = PredictionInput(
        **{
            "Type": "L",
            "Air temperature [K]": 298.1,
            "Process temperature [K]": 308.6,
            "Rotational speed [rpm]": 1551,
            "Torque [Nm]": 42.8,
            "Tool wear [min]": 0,
        }
    )

    response = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
        explanation_service=artifacts.explanation_service,
    )
    explanation = response.explanation

    assert explanation.available is True
    assert {
        item.feature for item in explanation.features
    } == {
        "Type",
        "Air temperature [K]",
        "Process temperature [K]",
        "Rotational speed [rpm]",
        "Torque [Nm]",
        "Tool wear [min]",
    }
    assert all(math.isfinite(item.shap_value) for item in explanation.features)
    assert {
        item.impact for item in explanation.features
    } >= {"increases_failure", "decreases_failure"}
    assert all(
        item.impact
        == (
            "low_impact"
            if abs(item.shap_value) < 1e-8
            else "increases_failure"
            if item.shap_value > 0
            else "decreases_failure"
        )
        for item in explanation.features
    )
    assert [
        abs(item.shap_value) for item in explanation.features
    ] == sorted(
        [abs(item.shap_value) for item in explanation.features],
        reverse=True,
    )
    assert explanation.base_value + sum(
        item.shap_value for item in explanation.features
    ) == pytest.approx(explanation.explained_value, abs=1e-6)
    assert explanation.explained_value == pytest.approx(
        response.failure_probability, abs=1e-6
    )


def test_transformed_feature_mapping_is_complete(artifacts):
    service = artifacts.explanation_service
    preprocessor = artifacts.model.named_steps["preprocessor"]
    transformed_names = {
        str(name) for name in preprocessor.get_feature_names_out()
    }

    assert set(service._feature_mapping) == transformed_names
    assert set(service._feature_mapping.values()) == set(
        preprocessor.feature_names_in_
    )
    assert {
        name
        for name, original_name in service._feature_mapping.items()
        if original_name == "Type"
    } == {
        "cat__Type_H",
        "cat__Type_L",
        "cat__Type_M",
    }


def test_prediction_is_unchanged_when_shap_is_added(artifacts):
    input_data = PredictionInput(
        **{
            "Type": "L",
            "Air temperature [K]": 298.9,
            "Process temperature [K]": 309.1,
            "Rotational speed [rpm]": 2861,
            "Torque [Nm]": 4.6,
            "Tool wear [min]": 143,
        }
    )

    without_shap = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
    )
    with_shap = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
        explanation_service=artifacts.explanation_service,
    )

    assert with_shap.prediction == without_shap.prediction
    assert with_shap.prediction_label == without_shap.prediction_label
    assert with_shap.failure_probability == without_shap.failure_probability
    assert with_shap.threshold == without_shap.threshold


@pytest.mark.parametrize(
    "failure",
    [
        ExplanationError("SHAP failed"),
        RuntimeError("Unexpected SHAP failure"),
    ],
)
def test_shap_failure_keeps_prediction_available(artifacts, failure):
    class FailingExplanationService:
        def explain(self, input_frame, failure_probability):
            raise failure

    input_data = PredictionInput(
        **{
            "Type": "L",
            "Air temperature [K]": 298.9,
            "Process temperature [K]": 309.1,
            "Rotational speed [rpm]": 2861,
            "Torque [Nm]": 4.6,
            "Tool wear [min]": 143,
        }
    )

    response = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
        explanation_service=FailingExplanationService(),
    )

    assert response.prediction == 1
    assert response.failure_probability == pytest.approx(0.9)
    assert response.explanation.available is False
    assert "unavailable" in response.explanation.message.lower()