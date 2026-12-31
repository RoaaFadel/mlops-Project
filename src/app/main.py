
"""FastAPI endpoints for serving the promoted telecom churn model."""

import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from src import schema
from src.app.tracing import new_trace_id, trace_span

logger = logging.getLogger(__name__)
DEFAULT_MODEL_PATH = Path(os.getenv("MODEL_PATH", "models/model.joblib"))

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)

HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
)

CHURN_PREDICTION_PROBABILITY = Histogram(
    "churn_prediction_probability",
    "Distribution of predicted churn probabilities",
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0),
)


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenure_months: FiniteFloat = Field(ge=0)
    monthly_charges: FiniteFloat = Field(ge=0)
    support_calls: FiniteFloat = Field(ge=0)
    contract: Literal["two-year", "one-year", "month-to-month"]
    internet_service: Literal["fiber", "dsl", "none"]


class PredictionResponse(BaseModel):
    prediction: Literal["No", "Yes"]
    churn_probability: FiniteFloat = Field(ge=0, le=1)


def load_model(model_path: Path):
    if not model_path.is_file():
        raise FileNotFoundError(f"Model artifact was not found: {model_path}")
    return joblib.load(model_path)


@asynccontextmanager
async def lifespan(application: FastAPI):
    if application.state.model is None:
        try:
            application.state.model = load_model(application.state.model_path)
            application.state.model_load_error = None
            logger.info("Churn model loaded successfully")
        except Exception as exc:
            application.state.model_load_error = str(exc)
            logger.exception("Could not load churn model")
    yield


def create_app(model=None, model_path: Path | str | None = None) -> FastAPI:
    application = FastAPI(
        title="Telecom Customer Churn API",
        description="Predicts the probability that a telecom customer will churn.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.model = model
    application.state.model_path = Path(model_path) if model_path else DEFAULT_MODEL_PATH
    application.state.model_load_error = None

    @application.middleware("http")
    async def record_metrics(request: Request, call_next):
        trace_id = request.headers.get("X-Trace-Id") or new_trace_id()
        request.state.trace_id = trace_id
        start_time = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Trace-Id"] = trace_id
        duration = time.perf_counter() - start_time

        path = request.url.path
        if path != "/metrics":
            HTTP_REQUESTS.labels(
                method=request.method,
                path=path,
                status=str(response.status_code),
            ).inc()
            HTTP_REQUEST_DURATION.labels(
                method=request.method,
                path=path,
            ).observe(duration)

        return response

    @application.get("/metrics")
    def metrics():
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST,
        )

    @application.get("/health")
    def health(request: Request):
        if request.app.state.model is None:
            raise HTTPException(
                status_code=503,
                detail="Prediction model is not available",
            )
        return {"status": "ok", "model_loaded": True}

    @application.post("/predict", response_model=PredictionResponse)
    def predict(payload: PredictionRequest, request: Request):
        model = request.app.state.model
        if model is None:
            raise HTTPException(
                status_code=503,
                detail="Prediction model is not available",
            )

        trace_id = getattr(request.state, "trace_id", None) or new_trace_id()
        with trace_span(
            trace_id,
            "retrieval",
            "feature_frame_build",
            metadata={"feature_count": len(schema.FEATURES)},
        ) as prep_span_id:
            features = pd.DataFrame([payload.model_dump()])[schema.FEATURES]
        try:
            with trace_span(
                trace_id,
                "tool_call",
                "model_predict_proba",
                parent_span_id=prep_span_id,
                metadata={"rows": len(features)},
            ):
                probabilities = model.predict_proba(features)
            classes = list(getattr(model, "classes_", [0, 1]))
            positive_class_index = classes.index(1)
            churn_probability = float(probabilities[0][positive_class_index])
            if not 0.0 <= churn_probability <= 1.0:
                raise ValueError("Model returned a probability outside [0, 1]")
        except Exception as exc:
            logger.exception("Model prediction failed")
            raise HTTPException(
                status_code=500,
                detail="The model could not generate a prediction",
            ) from exc

        CHURN_PREDICTION_PROBABILITY.observe(churn_probability)

        prediction = "Yes" if churn_probability >= 0.5 else "No"
        return PredictionResponse(
            prediction=prediction,
            churn_probability=churn_probability,
        )

    return application


app = create_app()
