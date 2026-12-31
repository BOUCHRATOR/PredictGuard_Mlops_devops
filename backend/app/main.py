"""FastAPI application for PredictGuard machine failure prediction."""

from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from backend.app.database.connection import (
    DatabaseError,
    create_database_tables,
    get_db,
)
from backend.app.repositories.prediction_repository import PredictionRepository
from backend.app.schemas.prediction import PredictionInput, PredictionResponse
from backend.app.schemas.prediction import (
    PredictionHistoryResponse,
    PredictionStatsResponse,
)
from backend.app.services.history_service import prediction_to_history
from backend.app.services.prediction_service import (
    PredictionError,
    predict_machine_failure,
)
from backend.app.utils.model_loader import (
    ArtifactLoadError,
    ModelArtifacts,
    load_model_artifacts,
)


class ProjectInfoResponse(BaseModel):
    """Project metadata returned by the root endpoint."""

    name: str
    description: str
    version: str
    documentation_url: str


class HealthResponse(BaseModel):
    """API and model readiness status."""

    model_config = ConfigDict(protected_namespaces=())

    status: str
    api: str
    model: str
    model_version: str
    threshold: float = Field(ge=0, le=1)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load required artifacts once during application startup."""

    try:
        app.state.model_artifacts = load_model_artifacts()
        create_database_tables()
    except ArtifactLoadError as exc:
        raise RuntimeError(f"PredictGuard startup failed: {exc}") from exc
    except DatabaseError as exc:
        raise RuntimeError("PredictGuard database initialization failed.") from exc
    yield


app = FastAPI(
    title="PredictGuard API",
    description="Predictive maintenance API for industrial machine failure detection.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Return a readable 422 response for invalid prediction input."""

    return JSONResponse(
        status_code=422,
        content={
            "detail": "Invalid prediction input.",
            "errors": jsonable_encoder(exc.errors()),
        },
    )


@app.exception_handler(PredictionError)
async def prediction_error_handler(
    request: Request, exc: PredictionError
) -> JSONResponse:
    """Return a clear server error for an invalid model inference result."""

    return JSONResponse(status_code=500, content={"detail": str(exc)})


@app.exception_handler(DatabaseError)
async def database_error_handler(
    request: Request, exc: DatabaseError
) -> JSONResponse:
    """Return a generic database error without exposing internals."""

    return JSONResponse(
        status_code=503,
        content={"detail": "Database operation failed."},
    )


def _get_artifacts(request: Request) -> ModelArtifacts:
    artifacts: Any = getattr(request.app.state, "model_artifacts", None)
    if artifacts is None:
        raise HTTPException(status_code=503, detail="Model artifacts are not loaded.")
    return artifacts


@app.get("/", response_model=ProjectInfoResponse, tags=["Project"])
def root() -> ProjectInfoResponse:
    """Return basic PredictGuard project information."""

    return ProjectInfoResponse(
        name="PredictGuard",
        description="AI4I predictive maintenance failure classification API.",
        version="1.0.0",
        documentation_url="/docs",
    )


@app.get("/health", response_model=HealthResponse, tags=["Project"])
def health(request: Request) -> HealthResponse:
    """Report API readiness and the loaded model threshold."""

    artifacts = _get_artifacts(request)
    return HealthResponse(
        status="healthy",
        api="operational",
        model="loaded",
        model_version=artifacts.model_version,
        threshold=artifacts.threshold,
    )


@app.post("/predict", response_model=PredictionResponse, tags=["Predictions"])
def predict(
    input_data: PredictionInput,
    request: Request,
    session: Session = Depends(get_db),
) -> PredictionResponse:
    """Classify a machine as normal or failure detected."""

    artifacts = _get_artifacts(request)
    response = predict_machine_failure(
        input_data=input_data,
        model=artifacts.model,
        threshold=artifacts.threshold,
        explanation_service=artifacts.explanation_service,
    )
    PredictionRepository().save_prediction(
        session=session,
        input_data=input_data,
        response=response,
    )
    return response


@app.get(
    "/predictions/stats",
    response_model=PredictionStatsResponse,
    tags=["History"],
)
def prediction_stats(
    session: Session = Depends(get_db),
) -> PredictionStatsResponse:
    """Calculate prediction statistics from persisted records."""

    stats = PredictionRepository().get_stats(session)
    return PredictionStatsResponse(**stats)


@app.get(
    "/predictions",
    response_model=list[PredictionHistoryResponse],
    tags=["History"],
)
def prediction_history(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
    session: Session = Depends(get_db),
) -> list[PredictionHistoryResponse]:
    """Retrieve predictions from newest to oldest."""

    records = PredictionRepository().list_predictions(
        session=session,
        skip=skip,
        limit=limit,
    )
    return [prediction_to_history(record) for record in records]


@app.get(
    "/predictions/{prediction_id}",
    response_model=PredictionHistoryResponse,
    tags=["History"],
)
def prediction_detail(
    prediction_id: UUID,
    session: Session = Depends(get_db),
) -> PredictionHistoryResponse:
    """Retrieve one persisted prediction and its SHAP explanation."""

    record = PredictionRepository().get_by_id(
        session=session,
        prediction_id=prediction_id,
    )
    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Prediction not found.",
        )
    return prediction_to_history(record)
