"""Database repository and ORM tests using an isolated SQLite database."""

from uuid import uuid4

import pytest
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from backend.app.database.base import Base
from backend.app.database.connection import create_database_engine
from backend.app.models.prediction import (
    FeatureContributionRecord,
    PredictionRecord,
)
from backend.app.repositories.prediction_repository import PredictionRepository
from backend.app.schemas.prediction import (
    ExplanationResponse,
    ExplanationUnavailable,
    FeatureContribution,
    PredictionInput,
    PredictionResponse,
)
from backend.app.services.history_service import prediction_to_history


@pytest.fixture
def database_session():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_database_connection():
    engine = create_database_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT 1")).scalar_one() == 1
    engine.dispose()


def test_mysql_dialect_engine_is_configured():
    engine = create_database_engine(
        "mysql+pymysql://username:password@localhost:3306/predictguard"
    )
    assert engine.dialect.name == "mysql"
    assert engine.dialect.driver == "pymysql"
    assert engine.pool._recycle == 1800
    engine.dispose()


def test_mysql_ddl_compiles_with_expected_types():
    prediction_ddl = str(
        CreateTable(PredictionRecord.__table__).compile(
            dialect=mysql.dialect()
        )
    )
    contribution_ddl = str(
        CreateTable(FeatureContributionRecord.__table__).compile(
            dialect=mysql.dialect()
        )
    )

    assert "CHAR(32)" in prediction_ddl
    assert "DOUBLE" in prediction_ddl
    assert "id INTEGER NOT NULL AUTO_INCREMENT" in contribution_ddl
    assert "ON DELETE CASCADE" in contribution_ddl


def _prediction_response() -> PredictionResponse:
    return PredictionResponse(
        prediction=1,
        prediction_label="Failure detected",
        failure_probability=0.9,
        threshold=0.3,
        message="Failure detected.",
        explanation=ExplanationResponse(
            base_value=0.1,
            explained_value=0.9,
            features=[
                FeatureContribution(
                    feature="Type",
                    value="L",
                    shap_value=0.2,
                    impact="increases_failure",
                ),
                FeatureContribution(
                    feature="Torque [Nm]",
                    value=4.6,
                    shap_value=0.6,
                    impact="increases_failure",
                ),
            ],
        ),
    )


def _input_data() -> PredictionInput:
    return PredictionInput(
        **{
            "Type": "L",
            "Air temperature [K]": 298.9,
            "Process temperature [K]": 309.1,
            "Rotational speed [rpm]": 2861,
            "Torque [Nm]": 4.6,
            "Tool wear [min]": 143,
        }
    )


def test_repository_saves_prediction_and_shap_contributions(
    database_session,
):
    repository = PredictionRepository()
    response = _prediction_response()

    prediction_id = repository.save_prediction(
        database_session,
        _input_data(),
        response,
    )
    database_session.commit()

    record = repository.get_by_id(database_session, prediction_id)
    assert record is not None
    assert record.prediction == 1
    assert response.prediction_id == prediction_id
    assert [item.feature for item in record.contributions] == [
        "Type",
        "Torque [Nm]",
    ]
    assert record.contributions[0].value_text == "L"
    assert record.contributions[1].value_float == pytest.approx(4.6)


def test_history_pagination_and_statistics(database_session):
    repository = PredictionRepository()
    normal_response = _prediction_response()
    normal_response.prediction = 0
    normal_response.prediction_label = "Normal"
    normal_response.failure_probability = 0.1

    repository.save_prediction(
        database_session,
        _input_data(),
        normal_response,
    )
    repository.save_prediction(
        database_session,
        _input_data(),
        _prediction_response(),
    )
    database_session.commit()

    all_records = repository.list_predictions(
        database_session,
        skip=0,
        limit=10,
    )
    page = repository.list_predictions(
        database_session,
        skip=0,
        limit=1,
    )
    assert len(all_records) == 2
    assert len(page) == 1

    history = prediction_to_history(all_records[0])
    assert history.prediction_id == all_records[0].id
    assert len(history.explanation.features) == 2

    stats = repository.get_stats(database_session)
    assert stats == {
        "total_predictions": 2,
        "normal_predictions": 1,
        "failure_predictions": 1,
        "failure_rate": 0.5,
    }


def test_repository_returns_none_for_unknown_prediction(database_session):
    record = PredictionRepository().get_by_id(
        database_session,
        uuid4(),
    )
    assert record is None


def test_repository_saves_unavailable_explanation(database_session):
    repository = PredictionRepository()
    response = _prediction_response()
    response.explanation = ExplanationUnavailable(
        message="SHAP explanation is unavailable."
    )

    prediction_id = repository.save_prediction(
        database_session,
        _input_data(),
        response,
    )
    database_session.commit()

    record = repository.get_by_id(database_session, prediction_id)
    assert record is not None
    assert record.explanation_available is False
    assert record.explanation_message == (
        "SHAP explanation is unavailable."
    )
    assert record.contributions == []


def test_cascade_delete_and_transaction_rollback(database_session):
    repository = PredictionRepository()
    prediction_id = repository.save_prediction(
        database_session,
        _input_data(),
        _prediction_response(),
    )
    database_session.commit()

    record = repository.get_by_id(database_session, prediction_id)
    assert record is not None
    database_session.delete(record)
    database_session.commit()

    contribution_count = database_session.execute(
        select(FeatureContributionRecord).where(
            FeatureContributionRecord.prediction_id == prediction_id
        )
    ).scalars().all()
    assert contribution_count == []

    rolled_back_id = repository.save_prediction(
        database_session,
        _input_data(),
        _prediction_response(),
    )
    database_session.rollback()
    assert repository.get_by_id(database_session, rolled_back_id) is None
