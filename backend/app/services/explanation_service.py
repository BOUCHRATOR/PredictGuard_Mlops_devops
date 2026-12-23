"""Local SHAP explanations for the trained PredictGuard pipeline."""

from typing import Any

import numpy as np
import pandas as pd
import shap

from backend.app.schemas.prediction import (
    ExplanationResponse,
    FeatureContribution,
)


LOW_IMPACT_THRESHOLD = 1e-8
SHAP_PROBABILITY_TOLERANCE = 1e-6


class ExplanationError(RuntimeError):
    """Raised when a valid prediction cannot be explained by SHAP."""


class ShapExplanationService:
    """Creates local explanations using one reusable TreeExplainer."""

    def __init__(self, pipeline: Any) -> None:
        self._explainer: Any = None
        self._initialization_error: str | None = None
        self._feature_mapping: dict[str, str] = {}
        self._original_features: tuple[str, ...] = ()

        try:
            preprocessor = pipeline.named_steps["preprocessor"]
            classifier = pipeline.named_steps["classifier"]
            if not callable(getattr(classifier, "predict_proba", None)):
                raise TypeError("The classifier does not provide predict_proba().")

            self._preprocessor = preprocessor
            self._classifier = classifier
            self._class_index = self._find_class_one_index(classifier.classes_)
            self._original_features = tuple(
                str(name) for name in preprocessor.feature_names_in_
            )
            self._feature_mapping = self._build_feature_mapping(preprocessor)
            self._explainer = shap.TreeExplainer(
                classifier, model_output="raw"
            )
        except Exception as exc:
            self._initialization_error = str(exc)

    @staticmethod
    def _find_class_one_index(classes: Any) -> int:
        class_indices = np.flatnonzero(np.asarray(classes) == 1)
        if len(class_indices) != 1:
            raise ValueError("The classifier must expose exactly one class 1.")
        return int(class_indices[0])

    def explain(
        self,
        input_frame: pd.DataFrame,
        failure_probability: float,
    ) -> ExplanationResponse:
        """Explain class 1 in probability space for one input row."""

        if self._explainer is None:
            raise ExplanationError(
                "SHAP explainer initialization failed."
            ) from None

        try:
            self._validate_input_features(input_frame)
            transformed = self._preprocessor.transform(input_frame)
            if hasattr(transformed, "toarray"):
                transformed = transformed.toarray()
            transformed_array = np.asarray(transformed)

            raw_shap_values = self._explainer.shap_values(transformed_array)
            contributions = self._extract_class_one_values(
                raw_shap_values, transformed_array.shape[1]
            )
            base_value = self._extract_base_value()
            transformed_feature_names = self._preprocessor.get_feature_names_out()
        except Exception as exc:
            raise ExplanationError(
                "SHAP could not compute a valid local explanation."
            ) from exc

        if transformed_array.shape != (1, len(transformed_feature_names)):
            raise ExplanationError(
                "The preprocessor returned an unexpected feature shape."
            )
        if contributions.shape != (len(transformed_feature_names),):
            raise ExplanationError(
                "SHAP returned an unexpected contribution shape."
            )

        grouped = self._group_contributions(
            transformed_feature_names,
            contributions,
        )
        explained_value = float(base_value + sum(grouped.values()))

        if not np.isclose(
            explained_value,
            failure_probability,
            rtol=0,
            atol=SHAP_PROBABILITY_TOLERANCE,
        ):
            raise ExplanationError(
                "SHAP explanation does not match the failure probability."
            )

        feature_contributions = [
            FeatureContribution(
                feature=feature,
                value=self._input_value(input_frame, feature),
                shap_value=float(grouped[feature]),
                impact=self._impact(grouped[feature]),
            )
            for feature in grouped
        ]
        feature_contributions.sort(
            key=lambda item: abs(item.shap_value), reverse=True
        )

        return ExplanationResponse(
            base_value=float(base_value),
            explained_value=explained_value,
            features=feature_contributions,
        )

    def _extract_class_one_values(
        self, raw_values: Any, feature_count: int
    ) -> np.ndarray:
        if isinstance(raw_values, list):
            if len(raw_values) <= self._class_index:
                raise ValueError("SHAP output does not contain class 1.")
            selected = np.asarray(raw_values[self._class_index])
            return self._flatten_single_row(selected, feature_count)

        values = np.asarray(raw_values)
        if values.ndim == 3:
            if values.shape[0] != 1:
                raise ValueError("SHAP output must contain one sample.")
            if (
                values.shape[1] == feature_count
                and values.shape[2] > self._class_index
            ):
                selected = values[0, :, self._class_index]
            elif (
                values.shape[2] == feature_count
                and values.shape[1] > self._class_index
            ):
                selected = values[0, self._class_index, :]
            else:
                raise ValueError("Unexpected three-dimensional SHAP output.")
            return self._validate_contribution_shape(selected, feature_count)

        if values.ndim == 2:
            if values.shape[0] != 1:
                raise ValueError("SHAP output must contain one sample.")
            return self._validate_contribution_shape(
                values[0], feature_count
            )

        if values.ndim == 1:
            return self._validate_contribution_shape(values, feature_count)

        raise ValueError("Unexpected SHAP output dimensions.")

    @staticmethod
    def _flatten_single_row(values: np.ndarray, feature_count: int) -> np.ndarray:
        if values.ndim == 3:
            if values.shape[0] != 1:
                raise ValueError("SHAP output must contain one sample.")
            if values.shape[1] == feature_count and values.shape[2] == 1:
                values = values[0, :, 0]
            elif values.shape[2] == feature_count and values.shape[1] == 1:
                values = values[0, 0, :]
            else:
                raise ValueError("Unexpected SHAP class output.")
        elif values.ndim == 2:
            if values.shape[0] != 1:
                raise ValueError("SHAP output must contain one sample.")
            values = values[0]

        return ShapExplanationService._validate_contribution_shape(
            values, feature_count
        )

    @staticmethod
    def _validate_contribution_shape(
        values: np.ndarray, feature_count: int
    ) -> np.ndarray:
        selected = np.asarray(values, dtype=float)
        if selected.shape != (feature_count,):
            raise ValueError("SHAP output does not match transformed features.")
        if not np.all(np.isfinite(selected)):
            raise ValueError("SHAP output contains a non-finite value.")
        return selected

    def _extract_base_value(self) -> float:
        expected = np.asarray(self._explainer.expected_value)
        if expected.ndim == 0:
            if self._class_index != 0:
                raise ValueError("SHAP base value does not include class 1.")
            return float(expected)
        if expected.ndim == 1:
            flat = expected
        elif expected.ndim == 2 and expected.shape[0] == 1:
            flat = expected[0]
        else:
            raise ValueError("Unexpected SHAP base-value shape.")
        if flat.size <= self._class_index:
            raise ValueError("SHAP base values do not include class 1.")
        base_value = float(flat[self._class_index])
        if not np.isfinite(base_value):
            raise ValueError("SHAP base value is not finite.")
        return base_value

    def _group_contributions(
        self,
        transformed_feature_names: np.ndarray,
        contributions: np.ndarray,
    ) -> dict[str, float]:
        grouped = {feature: 0.0 for feature in self._original_features}
        mapped_features: set[str] = set()

        for transformed_name, shap_value in zip(
            transformed_feature_names, contributions
        ):
            original_name = self._feature_mapping.get(str(transformed_name))
            if original_name is None:
                raise ExplanationError(
                    "A transformed feature has no original-feature mapping."
                )
            grouped[original_name] += float(shap_value)
            mapped_features.add(original_name)

        if mapped_features != set(self._original_features):
            raise ExplanationError(
                "One or more original features have no SHAP contribution."
            )
        return grouped

    def _validate_input_features(self, input_frame: pd.DataFrame) -> None:
        if tuple(input_frame.columns) != self._original_features:
            raise ExplanationError(
                "Input features do not match the fitted preprocessor."
            )

    @classmethod
    def _build_feature_mapping(
        cls, preprocessor: Any
    ) -> dict[str, str]:
        original_features = tuple(
            str(name) for name in preprocessor.feature_names_in_
        )
        transformed_feature_names = [
            str(name) for name in preprocessor.get_feature_names_out()
        ]
        mapping: dict[str, str] = {}

        for transformer_name, transformer, columns in (
            preprocessor.transformers_
        ):
            if transformer == "drop":
                continue
            if transformer == "passthrough":
                transformer_output_names = [str(name) for name in columns]
            else:
                transformer_output_names = [
                    str(name)
                    for name in transformer.get_feature_names_out(columns)
                ]

            prefix = f"{transformer_name}__"
            for transformer_output_name in transformer_output_names:
                transformed_name = prefix + transformer_output_name
                original_name = cls._match_original_feature(
                    transformed_name,
                    prefix,
                    [str(name) for name in columns],
                )
                if transformed_name in mapping:
                    raise ExplanationError(
                        "A transformed feature has multiple mappings."
                    )
                mapping[transformed_name] = original_name

        if (
            len(mapping) != len(transformed_feature_names)
            or set(mapping) != set(transformed_feature_names)
        ):
            raise ExplanationError(
                "Transformed features do not match the preprocessor output."
            )
        if set(mapping.values()) != set(original_features):
            raise ExplanationError(
                "One or more original features are not represented."
            )

        cls._validate_type_grouping(
            preprocessor,
            mapping,
            original_features,
        )
        return mapping

    @staticmethod
    def _match_original_feature(
        transformed_name: str,
        prefix: str,
        original_columns: list[str],
    ) -> str:
        feature_output_name = transformed_name.removeprefix(prefix)
        exact_matches = [
            name
            for name in original_columns
            if feature_output_name == name
        ]
        category_matches = [
            name
            for name in original_columns
            if feature_output_name.startswith(f"{name}_")
        ]
        candidates = exact_matches or category_matches
        if len(candidates) != 1:
            raise ExplanationError(
                "A transformed feature cannot be mapped unambiguously."
            )
        return candidates[0]

    @staticmethod
    def _validate_type_grouping(
        preprocessor: Any,
        mapping: dict[str, str],
        original_features: tuple[str, ...],
    ) -> None:
        if "Type" not in original_features:
            return

        type_outputs = [
            name for name, original_name in mapping.items()
            if original_name == "Type"
        ]
        if len(type_outputs) != 3:
            raise ExplanationError(
                "Type must produce exactly three transformed features."
            )

        category_values: set[str] = set()
        for _, transformer, columns in preprocessor.transformers_:
            if "Type" not in columns:
                continue
            categories = getattr(transformer, "categories_", None)
            if categories is None or len(categories) != 1:
                raise ExplanationError(
                    "Type must use a single-column OneHotEncoder."
                )
            category_values.update(str(value) for value in categories[0])

        if category_values != {"L", "M", "H"}:
            raise ExplanationError(
                "Type categories do not match L, M, and H."
            )
        if {name.rsplit("_", 1)[-1] for name in type_outputs} != {
            "L",
            "M",
            "H",
        }:
            raise ExplanationError(
                "Type transformed features are not grouped correctly."
            )

    @staticmethod
    def _input_value(input_frame: pd.DataFrame, feature: str) -> float | str:
        value = input_frame.iloc[0][feature]
        if isinstance(value, np.generic):
            value = value.item()
        if feature == "Type":
            return str(value)
        return float(value)

    @staticmethod
    def _impact(shap_value: float) -> str:
        if abs(shap_value) < LOW_IMPACT_THRESHOLD:
            return "low_impact"
        if shap_value > 0:
            return "increases_failure"
        return "decreases_failure"
