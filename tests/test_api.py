"""Automated tests for the FastAPI health and prediction endpoints."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from src.app.main import create_app


VALID_CUSTOMER = {
    "tenure_months": 24,
    "monthly_charges": 75.5,
    "support_calls": 2,
    "contract": "one-year",
    "internet_service": "fiber",
}


class FakeModel:
    """Small deterministic stand-in; tests the API without a model artifact."""

    classes_ = np.array([0, 1])

    def __init__(self, churn_probability=0.8, should_fail=False):
        self.churn_probability = churn_probability
        self.should_fail = should_fail
        self.last_columns = None

    def predict_proba(self, features):
        if self.should_fail:
            raise RuntimeError("simulated model failure")
        self.last_columns = list(features.columns)
        return np.array([[1 - self.churn_probability, self.churn_probability]])


def make_client(model=None, model_path="missing-model.joblib"):
    return TestClient(create_app(model=model, model_path=model_path))


def test_health_returns_ok_when_model_is_loaded():
    with make_client(FakeModel()) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "model_loaded": True}


def test_health_returns_503_when_model_is_missing():
    with make_client() as client:
        response = client.get("/health")
    assert response.status_code == 503


def test_predict_returns_yes_for_probability_above_threshold():
    with make_client(FakeModel(0.8)) as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 200
    assert response.json()["prediction"] == "Yes"
    assert response.json()["churn_probability"] == pytest.approx(0.8)


def test_predict_returns_no_for_probability_below_threshold():
    with make_client(FakeModel(0.2)) as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 200
    assert response.json()["prediction"] == "No"
    assert response.json()["churn_probability"] == pytest.approx(0.2)


def test_predict_threshold_of_half_is_yes():
    with make_client(FakeModel(0.5)) as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 200
    assert response.json()["prediction"] == "Yes"


def test_predict_rejects_missing_feature():
    customer = VALID_CUSTOMER.copy()
    customer.pop("tenure_months")
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_unknown_contract_category():
    customer = VALID_CUSTOMER | {"contract": "monthly"}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_unknown_internet_category():
    customer = VALID_CUSTOMER | {"internet_service": "satellite"}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_negative_tenure():
    customer = VALID_CUSTOMER | {"tenure_months": -1}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_negative_monthly_charges():
    customer = VALID_CUSTOMER | {"monthly_charges": -0.01}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_negative_support_calls():
    customer = VALID_CUSTOMER | {"support_calls": -1}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_rejects_unexpected_extra_field():
    customer = VALID_CUSTOMER | {"customer_id": "C-100"}
    with make_client(FakeModel()) as client:
        response = client.post("/predict", json=customer)
    assert response.status_code == 422


def test_predict_returns_503_when_model_is_not_loaded():
    with make_client() as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 503


def test_predict_returns_500_when_model_raises_error():
    with make_client(FakeModel(should_fail=True)) as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 500
    assert response.json()["detail"] == "The model could not generate a prediction"


def test_api_passes_features_in_training_schema_order():
    model = FakeModel(0.7)
    with make_client(model) as client:
        response = client.post("/predict", json=VALID_CUSTOMER)
    assert response.status_code == 200
    assert model.last_columns == [
        "tenure_months",
        "monthly_charges",
        "support_calls",
        "contract",
        "internet_service",
    ]

def test_metrics_endpoint_returns_prometheus_metrics():
    with make_client(FakeModel()) as client:
        response = client.get("/metrics")

    assert response.status_code == 200
    assert "text/plain" in response.headers["content-type"]
    assert "http_requests_total" in response.text
    assert "http_request_duration_seconds" in response.text
