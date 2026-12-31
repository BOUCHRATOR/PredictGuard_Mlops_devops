"""Compare persisted prediction inputs with the AI4I training baseline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import select

from backend.app.database.connection import SessionLocal
from backend.app.models.prediction import PredictionRecord
from ml.train import CATEGORICAL_FEATURES, DEFAULT_DATA_PATH, NUMERICAL_FEATURES


def numeric_comparison(
    baseline: pd.Series, observed: pd.Series
) -> dict[str, float | int | None]:
    """Summarize an input feature and its mean shift from the baseline."""

    baseline_values = pd.to_numeric(baseline, errors="raise")
    observed_values = pd.to_numeric(observed, errors="raise")
    baseline_std = float(baseline_values.std(ddof=0))
    observed_std = float(observed_values.std(ddof=0))
    return {
        "baseline_count": int(baseline_values.count()),
        "observed_count": int(observed_values.count()),
        "baseline_mean": float(baseline_values.mean()),
        "observed_mean": (
            float(observed_values.mean()) if not observed_values.empty else None
        ),
        "baseline_std": baseline_std,
        "observed_std": observed_std if not observed_values.empty else None,
        "mean_shift_in_baseline_std": (
            float((observed_values.mean() - baseline_values.mean()) / baseline_std)
            if baseline_std > 0 and not observed_values.empty
            else None
        ),
        "observed_min": float(observed_values.min()) if not observed_values.empty else None,
        "observed_max": float(observed_values.max()) if not observed_values.empty else None,
    }


def categorical_comparison(
    baseline: pd.Series, observed: pd.Series
) -> dict[str, dict[str, float | int]]:
    """Return baseline/live category proportions using the same category set."""

    categories = sorted(
        set(baseline.dropna().astype(str)) | set(observed.dropna().astype(str))
    )
    baseline_counts = baseline.astype(str).value_counts()
    observed_counts = observed.astype(str).value_counts()
    baseline_total = max(int(baseline_counts.sum()), 1)
    observed_total = max(int(observed_counts.sum()), 1)
    return {
        category: {
            "baseline_count": int(baseline_counts.get(category, 0)),
            "observed_count": int(observed_counts.get(category, 0)),
            "baseline_share": float(baseline_counts.get(category, 0) / baseline_total),
            "observed_share": float(observed_counts.get(category, 0) / observed_total),
        }
        for category in categories
    }


def compare_inputs(baseline: pd.DataFrame, observed: pd.DataFrame) -> dict[str, Any]:
    """Build a read-only profile report; it does not classify drift as failure."""

    return {
        "baseline_rows": int(len(baseline)),
        "observed_rows": int(len(observed)),
        "numeric_features": {
            feature: numeric_comparison(baseline[feature], observed[feature])
            for feature in NUMERICAL_FEATURES
        },
        "categorical_features": {
            feature: categorical_comparison(baseline[feature], observed[feature])
            for feature in CATEGORICAL_FEATURES
        },
        "interpretation": (
            "Descriptive comparison only. Review notable changes with domain "
            "context; this report does not claim drift or model degradation."
        ),
    }


def load_observed_inputs(limit: int) -> pd.DataFrame:
    """Read the newest persisted model inputs without changing the database."""

    statement = (
        select(
            PredictionRecord.machine_type.label("Type"),
            PredictionRecord.air_temperature_k.label("Air temperature [K]"),
            PredictionRecord.process_temperature_k.label("Process temperature [K]"),
            PredictionRecord.rotational_speed_rpm.label("Rotational speed [rpm]"),
            PredictionRecord.torque_nm.label("Torque [Nm]"),
            PredictionRecord.tool_wear_min.label("Tool wear [min]"),
        )
        .order_by(PredictionRecord.created_at.desc())
        .limit(limit)
    )
    with SessionLocal() as session:
        rows = session.execute(statement).mappings().all()
    return pd.DataFrame(rows, columns=CATEGORICAL_FEATURES + NUMERICAL_FEATURES)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH)
    parser.add_argument("--limit", type=int, default=1000)
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be at least 1")

    columns = CATEGORICAL_FEATURES + NUMERICAL_FEATURES
    baseline = pd.read_csv(args.data)[columns]
    observed = load_observed_inputs(args.limit)
    print(json.dumps(compare_inputs(baseline, observed), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
