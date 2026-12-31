"""Reproducibly train and evaluate a versioned PredictGuard model artifact."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "raw" / "ai4i2020.csv"
DEFAULT_OUTPUT_ROOT = PROJECT_ROOT / "artifacts" / "versions"
THRESHOLD = 0.3
RANDOM_STATE = 42
TEST_SIZE = 0.2
VALIDATION_SIZE = 0.2
NUMERICAL_FEATURES = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]
CATEGORICAL_FEATURES = ["Type"]
FEATURES = CATEGORICAL_FEATURES + NUMERICAL_FEATURES
TARGET = "Machine failure"


def sha256_file(path: Path) -> str:
    """Return a streaming SHA-256 digest for a file."""

    digest = hashlib.sha256()
    with path.open("rb") as file_handle:
        for chunk in iter(lambda: file_handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_pipeline() -> Pipeline:
    """Build the final Random Forest pipeline used by the current API."""

    preprocessor = ColumnTransformer(
        transformers=[
            ("num", "passthrough", NUMERICAL_FEATURES),
            (
                "cat",
                OneHotEncoder(handle_unknown="ignore"),
                CATEGORICAL_FEATURES,
            ),
        ]
    )
    classifier = RandomForestClassifier(
        n_estimators=100,
        random_state=RANDOM_STATE,
        n_jobs=-1,
    )
    return Pipeline(
        steps=[("preprocessor", preprocessor), ("classifier", classifier)]
    )


def metrics_at_threshold(
    y_true: pd.Series | np.ndarray,
    probabilities: np.ndarray,
    threshold: float = THRESHOLD,
) -> dict[str, Any]:
    """Calculate binary classification metrics on the configured threshold."""

    predictions = (np.asarray(probabilities) >= threshold).astype(int)
    return {
        "threshold": threshold,
        "accuracy": float(accuracy_score(y_true, predictions)),
        "precision": float(precision_score(y_true, predictions, zero_division=0)),
        "recall": float(recall_score(y_true, predictions, zero_division=0)),
        "f1": float(f1_score(y_true, predictions, zero_division=0)),
        "confusion_matrix_labels_0_1": confusion_matrix(
            y_true, predictions, labels=[0, 1]
        ).tolist(),
        "classification_report": classification_report(
            y_true,
            predictions,
            labels=[0, 1],
            output_dict=True,
            zero_division=0,
        ),
    }


def train_and_save(data_path: Path, output_root: Path) -> dict[str, Any]:
    """Train the existing recipe and save a new immutable version directory."""

    if not data_path.is_file():
        raise FileNotFoundError(f"Dataset not found: {data_path}")

    dataset = pd.read_csv(data_path)
    required_columns = set(FEATURES + [TARGET])
    missing_columns = sorted(required_columns - set(dataset.columns))
    if missing_columns:
        raise ValueError(f"Dataset is missing required columns: {missing_columns}")

    selected = dataset[FEATURES + [TARGET]].copy()
    if selected.isna().any().any():
        raise ValueError("Model columns contain missing values.")
    if not set(selected[TARGET].unique()).issubset({0, 1}):
        raise ValueError("Target column must contain only binary labels 0 and 1.")

    features = selected[FEATURES]
    target = selected[TARGET].astype(int)
    x_train, x_test, y_train, y_test = train_test_split(
        features,
        target,
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=target,
    )
    x_fit, x_validation, y_fit, y_validation = train_test_split(
        x_train,
        y_train,
        test_size=VALIDATION_SIZE,
        random_state=RANDOM_STATE,
        stratify=y_train,
    )

    model = make_pipeline()
    model.fit(x_fit, y_fit)
    class_one_index = int(np.flatnonzero(model.classes_ == 1)[0])

    evaluation = {
        "train_fit": metrics_at_threshold(
            y_fit, model.predict_proba(x_fit)[:, class_one_index]
        ),
        "validation": metrics_at_threshold(
            y_validation,
            model.predict_proba(x_validation)[:, class_one_index],
        ),
        "test": metrics_at_threshold(
            y_test, model.predict_proba(x_test)[:, class_one_index]
        ),
    }

    dataset_digest = sha256_file(data_path)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    version = f"{timestamp}-{dataset_digest[:12]}"
    version_dir = output_root / version
    version_dir.mkdir(parents=True, exist_ok=False)

    model_path = version_dir / "predictguard_model.pkl"
    threshold_path = version_dir / "predictguard_threshold.pkl"
    joblib.dump(model, model_path)
    joblib.dump(THRESHOLD, threshold_path)

    metadata = {
        "model_version": version,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": {
            "name": "UCI AI4I 2020 Predictive Maintenance Dataset",
            "path": str(data_path.resolve().relative_to(PROJECT_ROOT)),
            "sha256": dataset_digest,
            "rows": int(len(dataset)),
            "class_counts": {
                str(label): int(count)
                for label, count in target.value_counts().sort_index().items()
            },
        },
        "features": FEATURES,
        "target": TARGET,
        "split": {
            "test_size": TEST_SIZE,
            "validation_size_of_training": VALIDATION_SIZE,
            "random_state": RANDOM_STATE,
        },
        "model_parameters": {
            "estimator": "RandomForestClassifier",
            "n_estimators": 100,
            "random_state": RANDOM_STATE,
            "class_weight": None,
        },
        "threshold": THRESHOLD,
        "versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
        },
        "artifacts": {
            "model": {
                "file": model_path.name,
                "sha256": sha256_file(model_path),
            },
            "threshold": {
                "file": threshold_path.name,
                "sha256": sha256_file(threshold_path),
            },
        },
        "metrics": evaluation,
        "promotion": "not_promoted; active artifacts were left untouched",
    }
    (version_dir / "metadata.json").write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return metadata


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = train_and_save(args.data.resolve(), args.output_root.resolve())
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
