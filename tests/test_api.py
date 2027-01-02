"""API tests for PredictGuard endpoints."""

from uuid import UUID

from fastapi.testclient import TestClient

from backend.app.database.connection import DatabaseError, get_db
from backend.app.main import app


VALID_INPUT = {
    "Type": "L",
    "Air temperature [K]": 298.1,
    "Process temperature [K]": 308.6,
    "Rotational speed [rpm]": 1551,
    "Torque [Nm]": 42.8,
    "Tool wear [min]": 0,
}


def test_root_endpoint():
    with TestClient(app) as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "PredictGuard"
    assert response.json()["documentation_url"] == "/docs"


def test_health_endpoint():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "healthy"
    assert body["api"] == "operational"
    assert body["model"] == "loaded"
    assert len(body["model_version"]) == 64
    assert all(character in "0123456789abcdef" for character in body["model_version"])
    assert body["threshold"] == 0.3


def test_successful_prediction_and_response_structure():
    with TestClient(app) as client:
        response = client.post("/predict", json=VALID_INPUT)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "prediction",
        "prediction_label",
        "failure_probability",
        "threshold",
        "message",
        "explanation",
        "prediction_id",
    }
    assert body["prediction"] in (0, 1)
    assert body["prediction_label"] in ("Normal", "Failure detected")
    assert 0 <= body["failure_probability"] <= 1
    assert body["threshold"] == 0.3
    assert body["explanation"]["available"] is True
    UUID(body["prediction_id"])


def test_prediction_history_pagination_details_and_stats():
    with TestClient(app) as client:
        prediction_response = client.post("/predict", json=VALID_INPUT)
        prediction_id = prediction_response.json()["prediction_id"]

        history_response = client.get(
            "/predictions",
            params={"skip": 0, "limit": 1},
        )
        detail_response = client.get(f"/predictions/{prediction_id}")
        stats_response = client.get("/predictions/stats")

    assert prediction_response.status_code == 200
    assert history_response.status_code == 200
    assert len(history_response.json()) == 1
    assert history_response.json()[0]["prediction_id"] == prediction_id
    assert detail_response.status_code == 200
    assert detail_response.json()["prediction_id"] == prediction_id
    assert len(detail_response.json()["explanation"]["features"]) == 6

    stats = stats_response.json()
    assert stats_response.status_code == 200
    assert stats["total_predictions"] >= 1
    assert stats["normal_predictions"] + stats["failure_predictions"] == (
        stats["total_predictions"]
    )
    assert 0 <= stats["failure_rate"] <= 1


def test_prediction_detail_returns_404_for_unknown_id():
    with TestClient(app) as client:
        response = client.get(
            "/predictions/00000000-0000-0000-0000-000000000000"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Prediction not found."


def test_invalid_pagination_is_rejected():
    with TestClient(app) as client:
        response = client.get("/predictions", params={"limit": 0})

    assert response.status_code == 422


def test_database_error_returns_generic_503():
    def failing_database():
        raise DatabaseError("Sensitive database details")
        yield

    app.dependency_overrides[get_db] = failing_database
    try:
        with TestClient(app) as client:
            response = client.post("/predict", json=VALID_INPUT)
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"detail": "Database operation failed."}


def test_invalid_input_rejection():
    invalid_input = {**VALID_INPUT, "Type": "X"}

    with TestClient(app) as client:
        response = client.post("/predict", json=invalid_input)

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid prediction input."


def test_valid_prediction_succeeds_after_invalid_input():
    invalid_input = {**VALID_INPUT, "Type": "X"}

    with TestClient(app) as client:
        invalid_response = client.post("/predict", json=invalid_input)
        valid_response = client.post("/predict", json=VALID_INPUT)

    assert invalid_response.status_code == 422
    assert invalid_response.json()["detail"] == "Invalid prediction input."
    assert valid_response.status_code == 200
    assert valid_response.json()["threshold"] == 0.3
    assert valid_response.json()["explanation"]["available"] is True
