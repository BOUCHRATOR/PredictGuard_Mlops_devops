"""Prediction request and response schemas."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PredictionInput(BaseModel):
    """Validated features required by the trained prediction pipeline."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    machine_type: Literal["L", "M", "H"] = Field(alias="Type")
    air_temperature_k: float = Field(
        alias="Air temperature [K]", gt=0, allow_inf_nan=False
    )
    process_temperature_k: float = Field(
        alias="Process temperature [K]", gt=0, allow_inf_nan=False
    )
    rotational_speed_rpm: float = Field(
        alias="Rotational speed [rpm]", gt=0, allow_inf_nan=False
    )
    torque_nm: float = Field(alias="Torque [Nm]", gt=0, allow_inf_nan=False)
    tool_wear_min: float = Field(
        alias="Tool wear [min]", ge=0, allow_inf_nan=False
    )


class FeatureContribution(BaseModel):
    """One original feature's local SHAP contribution."""

    feature: str
    value: float | str
    shap_value: float = Field(allow_inf_nan=False)
    impact: Literal[
        "increases_failure", "decreases_failure", "low_impact"
    ]


class ExplanationResponse(BaseModel):
    """A successful local SHAP explanation in probability space."""

    available: Literal[True] = True
    base_value: float = Field(allow_inf_nan=False)
    explained_value: float = Field(allow_inf_nan=False)
    features: list[FeatureContribution]


class ExplanationUnavailable(BaseModel):
    """An explicit fallback when SHAP cannot explain the prediction."""

    available: Literal[False] = False
    message: str


class PredictionResponse(BaseModel):
    """Result returned by the failure prediction endpoint."""

    prediction: Literal[0, 1]
    prediction_label: Literal["Normal", "Failure detected"]
    failure_probability: float = Field(ge=0, le=1)
    threshold: float = Field(ge=0, le=1)
    message: str
    explanation: ExplanationResponse | ExplanationUnavailable
    prediction_id: UUID | None = None


class PredictionHistoryResponse(PredictionResponse):
    """A persisted prediction with machine metadata and timestamp."""

    prediction_id: UUID
    created_at: datetime
    machine_type: Literal["L", "M", "H"]
    air_temperature_k: float
    process_temperature_k: float
    rotational_speed_rpm: float
    torque_nm: float
    tool_wear_min: float


class PredictionStatsResponse(BaseModel):
    """Aggregate prediction statistics calculated from MySQL."""

    total_predictions: int = Field(ge=0)
    normal_predictions: int = Field(ge=0)
    failure_predictions: int = Field(ge=0)
    failure_rate: float = Field(ge=0, le=1)