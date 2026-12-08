"""Lab 3: train several candidate models and record every run in MLflow.

    docker compose -f docker-compose.mlflow.yml up -d --wait     # the tracking server
    python -m src.train.train_mlflow

Each candidate becomes one MLflow run that records:
  parameters  which model and which settings          metrics   AUC, F1 overall and per slice, p95 latency, size
  data hash   which exact data file it learned from   signature what goes in and what comes out
  the model   so it can be loaded and served later    tags      which batch and which commit produced it

Your work is marked TODO. Everything else is plumbing that is already done, so spend your time on the decisions.
"""

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path

import joblib
import mlflow
from mlflow.tracking import MlflowClient
import numpy as np
import pandas as pd
from mlflow.models import infer_signature
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src import schema

DATA_FILE = os.getenv("DATA_FILE", "data/raw/telecom_churn.csv")
EXPERIMENT = "churn"
SLICE_COLUMN = "contract"  # F1 is also reported for each contract type; TODO: change it if you prefer another slice
BATCH = os.getenv("BATCH", os.getenv("GIT_SHA", "local")[:7])  # runs trained together share a batch tag
MIN_AUC = 0.70

def preprocessing() -> ColumnTransformer:
    return ColumnTransformer(
        [
            ("num", StandardScaler(), schema.NUMERIC),
            ("cat", OneHotEncoder(handle_unknown="ignore"), schema.CATEGORICAL),
        ]
    )


# TODO 1: choose at least three candidates and justify them in MODEL_SELECTION.md.
# Change the settings, not just the names: a different model family or a clearly different setting each time.
CANDIDATES = {
    "logreg": LogisticRegression(max_iter=1000),
    "random_forest": RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42),
    "gradient_boosting": GradientBoostingClassifier(random_state=42),
}


def p95_latency_ms(model, X: pd.DataFrame, n: int = 200) -> float:
    """How long one prediction takes, as the service would do it: one row at a time."""
    times = []
    for i in range(n):
        row = X.iloc[[i % len(X)]]
        start = time.perf_counter()
        model.predict_proba(row)
        times.append((time.perf_counter() - start) * 1000)
    return float(np.percentile(times, 95))


def size_kb(model) -> float:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "m.joblib"
        joblib.dump(model, path)
        return path.stat().st_size / 1024



def main() -> None:
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment(EXPERIMENT)

    df = schema.validate(pd.read_csv(DATA_FILE))

    # Normalize categorical values
    df["contract"] = df["contract"].replace({
        "Two year": "two-year",
        "One year": "one-year",
        "Month-to-month": "month-to-month",
    })

    df["internet_service"] = df["internet_service"].replace({
        "Fiber": "fiber",
        "DSL": "dsl",
        "No internet": "none",
    })

    # Encode target: No = 0, Yes = 1
    df["churn"] = df["churn"].map({"No": 0, "Yes": 1})

    if df["churn"].isna().any():
        raise ValueError("Unexpected values in churn column")

    X, y = df[schema.FEATURES], df[schema.TARGET]

    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    data_sha = hashlib.sha256(Path(DATA_FILE).read_bytes()).hexdigest()[:12]
    candidate_results = []

    for name, clf in CANDIDATES.items():
        model = Pipeline([
            ("prep", preprocessing()),
            ("clf", clf)
        ]).fit(X_tr, y_tr)

        proba = model.predict_proba(X_te)[:, 1]
        pred = (proba > 0.5).astype(int)

        with mlflow.start_run(run_name=name) as run:
            mlflow.log_param("model", name)
            mlflow.log_params({
                f"clf__{k}": v for k, v in clf.get_params().items()
            })
            mlflow.log_param("data_file", DATA_FILE)
            mlflow.log_param("data_sha256", data_sha)

            mlflow.set_tags({
                "batch": BATCH,
                "git_sha": os.getenv("GIT_SHA", "local")
            })

            metrics = {
                "auc": roc_auc_score(y_te, proba),
                "f1": f1_score(y_te, pred),
                "p95_latency_ms": p95_latency_ms(model, X_te),
                "size_kb": size_kb(model),
            }

            for value in X_te[SLICE_COLUMN].unique():
                mask = (X_te[SLICE_COLUMN] == value).to_numpy()
                metrics[f"f1_{SLICE_COLUMN}_{value}"] = f1_score(
                    y_te[mask], pred[mask], zero_division=0
                )

            mlflow.log_metrics({
                k: round(float(v), 4) for k, v in metrics.items()
            })

            signature_input = X_te.head(3).copy()
            signature_input[schema.NUMERIC] = (
             signature_input[schema.NUMERIC].astype("float64")
            )

            signature_output = model.predict(signature_input)

            signature = infer_signature(
              signature_input,
              signature_output
            )
            info = mlflow.sklearn.log_model(
                model,
                name="model",
                signature=signature,
                input_example=signature_input,
                skops_trusted_types=["sklearn.tree._tree.Tree"]
            )
            mlflow.set_tag("model_uri", info.model_uri)
            candidate_results.append({
                "name": name,
                "run_id": run.info.run_id,
                "model_uri": info.model_uri,
                "auc": metrics["auc"],
                "f1": metrics["f1"],
                "p95_latency_ms": metrics["p95_latency_ms"],
                "size_kb": metrics["size_kb"],
            })

            print(
                f"{name:18s} run {run.info.run_id[:8]}  "
                f"auc {metrics['auc']:.3f}  "
                f"f1 {metrics['f1']:.3f}  "
                f"p95 {metrics['p95_latency_ms']:.1f} ms  "
                f"size {metrics['size_kb']:.0f} KB"
            )

        # Promotion Gate
    eligible = [
        result for result in candidate_results
        if result["auc"] >= MIN_AUC
    ]

    client = mlflow.tracking.MlflowClient()

    if not eligible:
        for result in candidate_results:
            client.set_tag(
                result["run_id"],
                "promotion_status",
                "REJECTED"
            )

        raise SystemExit(
            f"Promotion Gate failed: no model achieved AUC >= {MIN_AUC}"
        )

    best = max(
        eligible,
        key=lambda result: (
            result["f1"],
            result["auc"],
            -result["p95_latency_ms"]
        )
    )

    for result in candidate_results:
        if result["run_id"] == best["run_id"]:
            status = "PROMOTED"
        elif result["auc"] >= MIN_AUC:
            status = "ELIGIBLE_NOT_SELECTED"
        else:
            status = "FAILED_QUALITY_GATE"

        client.set_tag(
            result["run_id"],
            "promotion_status",
            status
        )

        # Save the promoted model for the FastAPI service
    MODEL_DIR = Path("models")
    MODEL_DIR.mkdir(parents=True, exist_ok=True)

    promoted_model = mlflow.sklearn.load_model(best["model_uri"])
        # Register the promoted model in MLflow Model Registry
    REGISTERED_MODEL_NAME = "telecom-churn-classifier"

    registered_model = mlflow.register_model(
        model_uri=best["model_uri"],
        name=REGISTERED_MODEL_NAME
    )

    registry_client = MlflowClient()

    registry_client.set_registered_model_alias(
        name=REGISTERED_MODEL_NAME,
        alias="champion",
        version=registered_model.version
    )

    print(
        f"Registered model version: {registered_model.version}"
    )
    

    joblib.dump(promoted_model, MODEL_DIR / "model.joblib")

    metadata = {
        "model_version": os.getenv("GIT_SHA", "local")[:7],
        "model_name": best["name"],
        "registry_model_name": REGISTERED_MODEL_NAME,
        "registry_version": registered_model.version,
        "registry_alias": "champion",
        "run_id": best["run_id"],
        "data_file": DATA_FILE,
        "data_sha256": data_sha,
        "auc": round(best["auc"], 4),
        "f1": round(best["f1"], 4),
        "p95_latency_ms": round(best["p95_latency_ms"], 4),
        "size_kb": round(best["size_kb"], 4),
        "promotion_status": "PROMOTED",
    }

    (MODEL_DIR / "metadata.json").write_text(
        json.dumps(metadata, indent=2)
    )

    print(json.dumps({
        "batch": BATCH,
        "experiment": EXPERIMENT,
        "promotion_gate": metadata,
        "saved_model": str(MODEL_DIR / "model.joblib"),
    }, indent=2))


if __name__ == "__main__":
    main()
