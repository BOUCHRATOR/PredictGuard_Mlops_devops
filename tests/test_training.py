import numpy as np
import pandas as pd

from ml.monitor_inputs import categorical_comparison, numeric_comparison
from ml.train import FEATURES, THRESHOLD, metrics_at_threshold


def test_training_features_match_the_api_contract():
    assert FEATURES == [
        "Type",
        "Air temperature [K]",
        "Process temperature [K]",
        "Rotational speed [rpm]",
        "Torque [Nm]",
        "Tool wear [min]",
    ]


def test_threshold_metrics_include_confusion_matrix_and_threshold():
    result = metrics_at_threshold(
        np.array([0, 0, 1, 1]),
        np.array([0.1, 0.4, 0.3, 0.9]),
    )

    assert THRESHOLD == 0.3
    assert result["threshold"] == 0.3
    assert result["confusion_matrix_labels_0_1"] == [[1, 1], [0, 2]]
    assert result["accuracy"] == 0.75


def test_numeric_input_monitor_reports_standardized_mean_shift():
    result = numeric_comparison(
        pd.Series([0.0, 2.0]),
        pd.Series([1.0, 3.0]),
    )

    assert result["observed_count"] == 2
    assert result["mean_shift_in_baseline_std"] == 1.0


def test_categorical_input_monitor_compares_baseline_and_live_shares():
    result = categorical_comparison(
        pd.Series(["L", "L", "M"]),
        pd.Series(["M", "H"]),
    )

    assert result["L"]["baseline_share"] == 2 / 3
    assert result["L"]["observed_share"] == 0
    assert result["H"]["observed_share"] == 0.5
