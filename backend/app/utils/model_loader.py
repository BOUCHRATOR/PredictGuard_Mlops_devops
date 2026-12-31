"""Load and validate the trained model and decision threshold."""

import math
import hashlib
import pickle
from dataclasses import dataclass
from typing import Any

import joblib

from backend.app.config import MODEL_PATH, THRESHOLD_PATH
from backend.app.services.explanation_service import ShapExplanationService


class ArtifactLoadError(RuntimeError):
    """Raised when a required model artifact cannot be loaded or validated."""


@dataclass(frozen=True)
class ModelArtifacts:
    """The model and threshold loaded together for inference."""

    model: Any
    threshold: float
    explanation_service: Any
    model_version: str


def _load_artifact(path: Any, artifact_name: str) -> Any:
    try:
        return joblib.load(path)
    except FileNotFoundError as exc:
        raise ArtifactLoadError(
            f"{artifact_name} file was not found at {path}."
        ) from exc
    except (
        OSError,
        EOFError,
        ValueError,
        TypeError,
        AttributeError,
        ImportError,
        ModuleNotFoundError,
        pickle.UnpicklingError,
    ) as exc:
        raise ArtifactLoadError(
            f"{artifact_name} file at {path} is invalid or incompatible: {exc}"
        ) from exc


def _validate_model(model: Any) -> None:
    if not callable(getattr(model, "predict_proba", None)):
        raise ArtifactLoadError(
            "The model artifact does not provide a callable predict_proba() method."
        )

    classes = getattr(model, "classes_", None)
    if classes is None or 1 not in classes:
        raise ArtifactLoadError(
            "The model artifact does not expose class 1 in its classes_ attribute."
        )


def _validate_threshold(threshold: Any) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ArtifactLoadError(
            "The threshold artifact must contain a numeric value."
        )

    threshold_value = float(threshold)
    if not math.isfinite(threshold_value) or not 0 <= threshold_value <= 1:
        raise ArtifactLoadError(
            "The threshold artifact must contain a finite value between 0 and 1."
        )
    return threshold_value


def load_model_artifacts() -> ModelArtifacts:
    """Load and validate the model and threshold artifacts."""

    model = _load_artifact(MODEL_PATH, "Model")
    digest = hashlib.sha256()
    with MODEL_PATH.open("rb") as model_file:
        for chunk in iter(lambda: model_file.read(1024 * 1024), b""):
            digest.update(chunk)
    threshold = _load_artifact(THRESHOLD_PATH, "Threshold")
    _validate_model(model)
    threshold_value = _validate_threshold(threshold)
    explanation_service = ShapExplanationService(model)
    return ModelArtifacts(
        model=model,
        threshold=threshold_value,
        explanation_service=explanation_service,
        model_version=digest.hexdigest(),
    )
