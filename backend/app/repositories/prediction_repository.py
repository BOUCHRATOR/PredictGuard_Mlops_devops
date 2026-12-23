"""Persistence operations for prediction history."""

from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from backend.app.models.prediction import (
    FeatureContributionRecord,
    PredictionRecord,
)
from backend.app.schemas.prediction import (
    ExplanationResponse,
    PredictionInput,
    PredictionResponse,
)


class PredictionRepository:
    """Store and retrieve predictions and SHAP contributions."""

    def save_prediction(
        self,
        session: Session,
        input_data: PredictionInput,
        response: PredictionResponse,
    ) -> UUID:
        input_values = input_data.model_dump(by_alias=True)
        record = PredictionRecord(
            machine_type=input_values["Type"],
            air_temperature_k=input_values["Air temperature [K]"],
            process_temperature_k=input_values["Process temperature [K]"],
            rotational_speed_rpm=input_values["Rotational speed [rpm]"],
            torque_nm=input_values["Torque [Nm]"],
            tool_wear_min=input_values["Tool wear [min]"],
            prediction=response.prediction,
            prediction_label=response.prediction_label,
            failure_probability=response.failure_probability,
            threshold=response.threshold,
            message=response.message,
            explanation_available=response.explanation.available,
        )

        if isinstance(response.explanation, ExplanationResponse):
            record.explanation_base_value = response.explanation.base_value
            record.explanation_explained_value = (
                response.explanation.explained_value
            )
            record.contributions = [
                FeatureContributionRecord(
                    feature=item.feature,
                    position=position,
                    value_float=(
                        float(item.value)
                        if isinstance(item.value, float)
                        else None
                    ),
                    value_text=(
                        str(item.value)
                        if isinstance(item.value, str)
                        else None
                    ),
                    shap_value=item.shap_value,
                    impact=item.impact,
                )
                for position, item in enumerate(response.explanation.features)
            ]
        else:
            record.explanation_message = response.explanation.message

        session.add(record)
        session.flush()
        response.prediction_id = record.id
        return record.id

    def get_by_id(
        self, session: Session, prediction_id: UUID
    ) -> PredictionRecord | None:
        statement = (
            select(PredictionRecord)
            .options(selectinload(PredictionRecord.contributions))
            .where(PredictionRecord.id == prediction_id)
        )
        return session.execute(statement).scalar_one_or_none()

    def list_predictions(
        self, session: Session, skip: int, limit: int
    ) -> list[PredictionRecord]:
        statement = (
            select(PredictionRecord)
            .options(selectinload(PredictionRecord.contributions))
            .order_by(
                PredictionRecord.created_at.desc(),
                PredictionRecord.id.desc(),
            )
            .offset(skip)
            .limit(limit)
        )
        return list(session.execute(statement).scalars().all())

    def get_stats(self, session: Session) -> dict[str, int | float]:
        statement = select(
            func.count(PredictionRecord.id),
            func.sum(
                case((PredictionRecord.prediction == 0, 1), else_=0)
            ),
            func.sum(
                case((PredictionRecord.prediction == 1, 1), else_=0)
            ),
        )
        total, normal_count, failure_count = session.execute(
            statement
        ).one()
        total = int(total or 0)
        normal_count = int(normal_count or 0)
        failure_count = int(failure_count or 0)
        failure_rate = failure_count / total if total else 0.0
        return {
            "total_predictions": total,
            "normal_predictions": normal_count,
            "failure_predictions": failure_count,
            "failure_rate": failure_rate,
        }
