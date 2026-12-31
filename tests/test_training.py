import hashlib
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest

from ml import monitor_inputs, train
from ml.monitor_inputs import categorical_comparison, compare_inputs, numeric_comparison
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


def _training_frame(rows=40):
    return pd.DataFrame(
        {
            "Type": (["L", "M", "H", "L"] * (rows // 4))[:rows],
            "Air temperature [K]": [298.0 + index / 10 for index in range(rows)],
            "Process temperature [K]": [308.0 + index / 10 for index in range(rows)],
            "Rotational speed [rpm]": [1400 + index * 7 for index in range(rows)],
            "Torque [Nm]": [35.0 + index / 5 for index in range(rows)],
            "Tool wear [min]": [index % 40 for index in range(rows)],
            "Machine failure": [index % 2 for index in range(rows)],
        }
    )


def test_sha256_file_matches_standard_digest(tmp_path):
    artifact = tmp_path / "artifact.bin"
    artifact.write_bytes(b"predictguard-artifact")

    assert train.sha256_file(artifact) == hashlib.sha256(
        b"predictguard-artifact"
    ).hexdigest()


def test_train_and_save_rejects_missing_dataset(tmp_path):
    with pytest.raises(FileNotFoundError, match="Dataset not found"):
        train.train_and_save(tmp_path / "missing.csv", tmp_path / "versions")


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("missing_column", "Dataset is missing required columns"),
        ("missing_value", "Model columns contain missing values"),
        ("non_binary_target", "Target column must contain only binary labels"),
    ],
)
def test_train_and_save_rejects_invalid_dataset(tmp_path, mutation, message):
    frame = _training_frame()
    if mutation == "missing_column":
        frame = frame.drop(columns=["Type"])
    elif mutation == "missing_value":
        frame.loc[0, "Torque [Nm]"] = np.nan
    else:
        frame.loc[0, "Machine failure"] = 2

    data_path = tmp_path / f"{mutation}.csv"
    frame.to_csv(data_path, index=False)

    with pytest.raises(ValueError, match=message):
        train.train_and_save(data_path, tmp_path / "versions")


def test_train_and_save_writes_versioned_model_threshold_and_metadata(
    tmp_path, monkeypatch
):
    project_root = tmp_path / "project"
    data_path = project_root / "data" / "ai4i.csv"
    data_path.parent.mkdir(parents=True)
    _training_frame().to_csv(data_path, index=False)
    output_root = project_root / "artifacts" / "versions"
    monkeypatch.setattr(train, "PROJECT_ROOT", project_root)

    metadata = train.train_and_save(data_path, output_root)

    version_dir = output_root / metadata["model_version"]
    model_path = version_dir / "predictguard_model.pkl"
    threshold_path = version_dir / "predictguard_threshold.pkl"
    metadata_path = version_dir / "metadata.json"
    assert model_path.is_file()
    assert threshold_path.is_file()
    assert metadata_path.is_file()
    assert joblib.load(threshold_path) == THRESHOLD
    assert hasattr(joblib.load(model_path), "predict_proba")
    assert Path(metadata["dataset"]["path"]) == Path("data/ai4i.csv")
    assert metadata["artifacts"]["model"]["sha256"] == train.sha256_file(model_path)
    assert metadata["artifacts"]["threshold"]["sha256"] == train.sha256_file(
        threshold_path
    )
    assert metadata["promotion"].startswith("not_promoted")
    assert json.loads(metadata_path.read_text(encoding="utf-8")) == metadata


def test_train_main_parses_paths_and_prints_metadata(tmp_path, monkeypatch, capsys):
    data_path = tmp_path / "input.csv"
    output_root = tmp_path / "versions"
    expected = {"model_version": "test-version"}
    called = {}

    def fake_train(data, output):
        called["data"] = data
        called["output"] = output
        return expected

    monkeypatch.setattr(sys, "argv", ["train.py", "--data", str(data_path), "--output-root", str(output_root)])
    monkeypatch.setattr(train, "train_and_save", fake_train)

    train.main()

    assert called == {"data": data_path.resolve(), "output": output_root.resolve()}
    assert json.loads(capsys.readouterr().out) == expected


def test_numeric_input_monitor_handles_empty_values_and_constant_baseline():
    result = numeric_comparison(pd.Series([3.0, 3.0]), pd.Series([], dtype=float))

    assert result["observed_mean"] is None
    assert result["observed_std"] is None
    assert result["mean_shift_in_baseline_std"] is None
    assert result["observed_min"] is None
    assert result["observed_max"] is None


def test_categorical_input_monitor_handles_empty_series():
    result = categorical_comparison(pd.Series([], dtype=str), pd.Series([], dtype=str))

    assert result == {}


def test_compare_inputs_builds_complete_read_only_report():
    baseline = _training_frame(4)[FEATURES]
    observed = _training_frame(4).iloc[:2][FEATURES]

    report = compare_inputs(baseline, observed)

    assert report["baseline_rows"] == 4
    assert report["observed_rows"] == 2
    assert set(report["numeric_features"]) == set(train.NUMERICAL_FEATURES)
    assert set(report["categorical_features"]) == set(train.CATEGORICAL_FEATURES)
    assert "does not claim drift" in report["interpretation"]


def test_load_observed_inputs_maps_database_rows_without_mutation(monkeypatch):
    expected_row = {
        "Type": "L",
        "Air temperature [K]": 298.1,
        "Process temperature [K]": 308.6,
        "Rotational speed [rpm]": 1551,
        "Torque [Nm]": 42.8,
        "Tool wear [min]": 4,
    }
    session = pytest.importorskip("unittest.mock").MagicMock()
    session.__enter__.return_value = session
    session.execute.return_value.mappings.return_value.all.return_value = [expected_row]
    monkeypatch.setattr(monitor_inputs, "SessionLocal", lambda: session)

    observed = monitor_inputs.load_observed_inputs(5)

    session.execute.assert_called_once()
    assert observed.to_dict(orient="records") == [expected_row]
    assert list(observed.columns) == train.CATEGORICAL_FEATURES + train.NUMERICAL_FEATURES


def test_monitor_main_validates_limit_and_prints_report(tmp_path, monkeypatch, capsys):
    data_path = tmp_path / "baseline.csv"
    _training_frame(4).to_csv(data_path, index=False)
    observed = _training_frame(4).iloc[:2][FEATURES]
    monkeypatch.setattr(sys, "argv", ["monitor_inputs.py", "--data", str(data_path), "--limit", "2"])
    monkeypatch.setattr(monitor_inputs, "load_observed_inputs", lambda limit: observed)

    monitor_inputs.main()

    report = json.loads(capsys.readouterr().out)
    assert report["baseline_rows"] == 4
    assert report["observed_rows"] == 2


def test_monitor_main_rejects_non_positive_limit(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["monitor_inputs.py", "--limit", "0"])

    with pytest.raises(SystemExit) as error:
        monitor_inputs.main()

    assert error.value.code == 2
