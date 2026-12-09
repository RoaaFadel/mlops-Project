"""FastAPI endpoints for serving the promoted telecom churn model.

Run from the repository root with:
    uvicorn src.app.main:app --host 0.0.0.0 --port 8000

The service loads the complete scikit-learn Pipeline saved by the training
workflow. The pipeline itself performs scaling and one-hot encoding.
"""

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import joblib
import pandas as pd
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, FiniteFloat

from src import schema

logger = logging.getLogger(__name__)
DEFAULT_MODEL_PATH = Path(os.getenv("MODEL_PATH", "models/model.joblib"))


class PredictionRequest(BaseModel):
    """One customer record using the exact feature names expected by the model."""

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
    """Load a trusted joblib artifact containing the complete sklearn pipeline."""
    if not model_path.is_file():
        raise FileNotFoundError(f"Model artifact was not found: {model_path}")
    return joblib.load(model_path)


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Load the model once when the service starts, unless injected for testing."""
    if application.state.model is None:
        try:
            application.state.model = load_model(application.state.model_path)
            application.state.model_load_error = None
            logger.info("Churn model loaded successfully")
        except Exception as exc:  # keep the API process alive so health reports the problem
            application.state.model_load_error = str(exc)
            logger.exception("Could not load churn model")
    yield


def create_app(model=None, model_path: Path | str | None = None) -> FastAPI:
    """Application factory; model injection keeps API tests independent of MLflow."""
    application = FastAPI(
        title="Telecom Customer Churn API",
        description="Predicts the probability that a telecom customer will churn.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.model = model
    application.state.model_path = Path(model_path) if model_path else DEFAULT_MODEL_PATH
    application.state.model_load_error = None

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

        # Preserve the feature order defined by the shared training schema.
        features = pd.DataFrame([payload.model_dump()])[schema.FEATURES]
        try:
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

        prediction = "Yes" if churn_probability >= 0.5 else "No"
        return PredictionResponse(
            prediction=prediction,
            churn_probability=churn_probability,
        )

    return application


app = create_app()
