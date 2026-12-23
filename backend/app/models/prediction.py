"""Prediction and SHAP contribution database models."""

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.database.base import Base


class PredictionRecord(Base):
    """One machine prediction and its optional SHAP explanation."""

    __tablename__ = "predictions"
    __table_args__ = (
        CheckConstraint("prediction IN (0, 1)", name="ck_prediction_binary"),
        CheckConstraint(
            "machine_type IN ('L', 'M', 'H')",
            name="ck_machine_type",
        ),
        CheckConstraint(
            "failure_probability >= 0 AND failure_probability <= 1",
            name="ck_failure_probability_range",
        ),
        CheckConstraint(
            "threshold >= 0 AND threshold <= 1",
            name="ck_threshold_range",
        ),
        CheckConstraint(
            "(explanation_available = true "
            "AND explanation_base_value IS NOT NULL "
            "AND explanation_explained_value IS NOT NULL "
            "AND explanation_message IS NULL) "
            "OR "
            "(explanation_available = false "
            "AND explanation_base_value IS NULL "
            "AND explanation_explained_value IS NULL "
            "AND explanation_message IS NOT NULL)",
            name="ck_explanation_consistency",
        ),
        Index("ix_predictions_created_at", "created_at"),
        Index("ix_predictions_prediction", "prediction"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    machine_type: Mapped[str] = mapped_column(String(1), nullable=False)
    air_temperature_k: Mapped[float] = mapped_column(Double, nullable=False)
    process_temperature_k: Mapped[float] = mapped_column(Double, nullable=False)
    rotational_speed_rpm: Mapped[float] = mapped_column(Double, nullable=False)
    torque_nm: Mapped[float] = mapped_column(Double, nullable=False)
    tool_wear_min: Mapped[float] = mapped_column(Double, nullable=False)
    prediction: Mapped[int] = mapped_column(Integer, nullable=False)
    prediction_label: Mapped[str] = mapped_column(String(32), nullable=False)
    failure_probability: Mapped[float] = mapped_column(Double, nullable=False)
    threshold: Mapped[float] = mapped_column(Double, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    explanation_available: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )
    explanation_base_value: Mapped[float | None] = mapped_column(
        Double, nullable=True
    )
    explanation_explained_value: Mapped[float | None] = mapped_column(
        Double, nullable=True
    )
    explanation_message: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )

    contributions: Mapped[list["FeatureContributionRecord"]] = relationship(
        back_populates="prediction",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="FeatureContributionRecord.position",
    )


class FeatureContributionRecord(Base):
    """One original feature's SHAP contribution for a prediction."""

    __tablename__ = "feature_contributions"
    __table_args__ = (
        CheckConstraint(
            "impact IN ('increases_failure', "
            "'decreases_failure', 'low_impact')",
            name="ck_contribution_impact",
        ),
        CheckConstraint(
            "(value_float IS NOT NULL AND value_text IS NULL) "
            "OR "
            "(value_float IS NULL AND value_text IS NOT NULL)",
            name="ck_contribution_value",
        ),
        UniqueConstraint(
            "prediction_id",
            "feature",
            name="uq_feature_contributions_prediction_feature",
        ),
        Index(
            "ix_feature_contributions_prediction_id",
            "prediction_id",
        ),
        Index("ix_feature_contributions_feature", "feature"),
    )

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    prediction_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("predictions.id", ondelete="CASCADE"),
        nullable=False,
    )
    feature: Mapped[str] = mapped_column(String(64), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    value_float: Mapped[float | None] = mapped_column(Double, nullable=True)
    value_text: Mapped[str | None] = mapped_column(String(32), nullable=True)
    shap_value: Mapped[float] = mapped_column(Double, nullable=False)
    impact: Mapped[str] = mapped_column(String(32), nullable=False)

    prediction: Mapped[PredictionRecord] = relationship(
        back_populates="contributions"
    )
