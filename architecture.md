# Architecture: Telecom Customer Churn Prediction Service

**Course:** AI381 Machine Learning Operations, Jordan University of Science and Technology

This document describes the implementation currently present in the repository. Section 12 gives the verification status, and section 13 lists limitations and missing components.

Related documents: [Runbook](RUNBOOK.md) and [Cost analysis](COST.md).

## 1. System overview

The system predicts whether a telecom customer will churn. It has four parts:

1. **Training and selection (manual):** `src/train/train_mlflow.py` trains three scikit-learn pipelines, logs them to MLflow, selects one, registers it and exports it to `models/`.
2. **Serving:** a FastAPI application loads `models/model.joblib` and exposes `GET /health` and `POST /predict`.
3. **Continuous integration and image delivery:** GitHub Actions tests the API, checks the model metadata, builds and scans a Docker image, and pushes it to GitHub Container Registry (GHCR) on pushes to `main`.
4. **Local deployment (manual):** Kubernetes manifests define two replicas of the API, documented for Minikube.

| Automated (GitHub Actions) | Manual |
|---|---|
| Unit tests, metadata gate, image build, smoke test, Trivy scan, GHCR push on `main` | Training, committing the exported model, local image build, loading into Minikube, applying manifests, rollout and rollback |

The serving application does not connect to MLflow. The exported model file committed to Git is the handover point between training and serving.

## 2. Architecture diagram

Solid arrows are performed by code or configuration once a process has started. Dotted arrows are manual steps.

```mermaid
flowchart TB
    subgraph DEV["Developer machine (manual)"]
        DATA["data/raw/telecom_churn.csv<br/>(not in the repository)"]
        TRAIN["src/train/train_mlflow.py"]
        MLF[("MLflow tracking and registry<br/>default localhost:5000")]
        ART["models/model.joblib<br/>models/metadata.json"]
    end

    subgraph GH["GitHub"]
        REPO["Repository"]
        CI["GitHub Actions<br/>test, gate, build, scan"]
        GHCR[("GHCR image<br/>push to main only")]
    end

    subgraph K8S["Local Minikube cluster"]
        SVC["Service<br/>NodePort 8000"]
        PODS["Deployment: 2 Pods<br/>FastAPI + model"]
    end

    CLIENT["API client"]
    IMG["Local image<br/>telecom-churn-api:local"]

    DATA -->|"read by"| TRAIN
    TRAIN -->|"logs and registers"| MLF
    TRAIN -->|"exports"| ART
    ART -.->|"commit and push"| REPO
    REPO -->|"push or pull request"| CI
    CI -->|"publishes"| GHCR
    REPO -.->|"docker build"| IMG
    IMG -.->|"load into Minikube<br/>and apply manifests"| PODS
    CLIENT -->|"HTTP"| SVC
    SVC --> PODS
```

The GHCR image is not consumed by the Kubernetes deployment. The cluster runs a separately built local image.

## 3. Component responsibilities

| Component | Location | Responsibility |
|---|---|---|
| Data contract | `src/schema.py` | Defines the five features and the target, and rejects data with missing columns |
| MLflow training pipeline | `src/train/train_mlflow.py` | Preprocessing, training, evaluation, selection, registration and export |
| Basic training script | `src/train/train.py` | Trains only Logistic Regression, without MLflow (see the warning below) |
| Model artifact | `models/model.joblib` | Complete pipeline: scaling, one-hot encoding and classifier |
| Model metadata | `models/metadata.json` | Records model type, metrics, run ID, registry version and promotion status |
| API | `src/app/main.py` | Model loading, input validation, health check and prediction |
| Tests | `tests/test_api.py` | API behaviour, using a fake model in place of the real artifact |
| Promotion check | `scripts/check_promotion.py` | Blocks the image build if the metadata does not meet the gate |
| Container | `Dockerfile` | Multi-stage Python 3.12 slim image, non-root user (UID 10001), health check |
| CI workflow | `.github/workflows/ci.yml` | Test, gate, build, scan and push |
| Kubernetes manifests | `k8s/deployment.yaml`, `k8s/service.yaml` | Deployment and Service |
| Dependencies | `requirements-serve.txt`, `requirements.txt`, `requirements-dev.txt` | Runtime only; runtime plus MLflow; adds test tools |

The features are `tenure_months`, `monthly_charges`, `support_calls`, `contract` and `internet_service`.

> **Warning:** `train.py` writes to `models/` by default. Running it replaces the exported model with Logistic Regression and writes metadata without `promotion_status` or `run_id`, so the CI gate fails. Use `train_mlflow.py` for releases.

## 4. ML training and evaluation flow

This flow is **manual**: a person runs `python -m src.train.train_mlflow`. CI never trains a model.

```mermaid
flowchart TD
    A["Read CSV (DATA_FILE)"] --> B["Check required columns<br/>src/schema.py"]
    B --> C["Normalize category values<br/>map churn: No=0, Yes=1"]
    C --> D["Stratified 80/20 split<br/>random_state=42"]
    D --> E["Fit three pipelines<br/>on the training split"]
    E --> F["Evaluate each on the test split"]
```

Every candidate is one scikit-learn `Pipeline`: `StandardScaler` for numeric features, `OneHotEncoder(handle_unknown="ignore")` for categorical features, then the classifier.

| Candidate | Settings in code |
|---|---|
| `logreg` | `LogisticRegression(max_iter=1000)` |
| `random_forest` | `RandomForestClassifier(n_estimators=200, max_depth=8, random_state=42)` |
| `gradient_boosting` | `GradientBoostingClassifier(random_state=42)` |

| Metric | How it is computed |
|---|---|
| `auc` | ROC AUC on the test split |
| `f1` | F1 with the positive class where probability is above 0.5 |
| `f1_contract_<value>` | F1 for each contract type in the test split |
| `p95_latency_ms` | 95th percentile of 200 single-row `predict_proba` calls |
| `size_kb` | Size of the pipeline saved with joblib |

The same test split is used to compare candidates and to report the winner's metrics. There is no separate validation set or cross-validation, so the reported scores may be optimistic.

## 5. MLflow tracking and model registry

The tracking URI is `MLFLOW_TRACKING_URI`, defaulting to `http://localhost:5000`. No server configuration is included in the repository.

| Logged per run (experiment `churn`) | Content |
|---|---|
| Parameters | Model name, classifier settings, `data_file`, `data_sha256` (first 12 characters) |
| Metrics | The metrics in section 4, rounded to four decimals |
| Tags | `batch`, `git_sha`, `model_uri`, `promotion_status` |
| Model | Pipeline with signature and input example |

The selected model is registered as `telecom-churn-classifier`, and the `champion` alias is moved to the new version.

The API never reads MLflow or the registry. It serves only the exported `models/model.joblib`.

## 6. Model promotion gate

There are two separate checks.

```mermaid
flowchart TD
    subgraph T["Gate 1: training script (manual run)"]
        E{"Any candidate with<br/>AUC of 0.70 or more?"}
        E -->|No| R["Tag all runs REJECTED<br/>and exit"]
        E -->|Yes| F["Select highest F1,<br/>then AUC, then lowest p95"]
        F --> G["Tag each run with<br/>its promotion status"]
        G --> H["Load winner, register it,<br/>set champion alias"]
        H --> I["Export model.joblib<br/>and metadata.json"]
    end
    subgraph C["Gate 2: scripts/check_promotion.py (CI)"]
        J{"Files and keys present,<br/>PROMOTED, AUC 0.70 or more?"}
        J -->|Yes| K["Image build may start,<br/>if tests also pass"]
        J -->|No| L["Job fails, no image build"]
    end
    I -.->|"manual commit and push"| J
```

### 6.1 Rules and limits

Run statuses in gate 1 are `PROMOTED`, `ELIGIBLE_NOT_SELECTED`, `FAILED_QUALITY_GATE`, or `REJECTED` when no candidate qualifies.

Gate 2 requires `models/model.joblib`, the metadata file, and the keys `auc`, `f1`, `promotion_status` and `run_id`.

- Gate 2 trusts the committed metadata. It does not query MLflow or check that the metadata matches `model.joblib`.
- There is no latency, size or per-slice threshold, and no comparison with the previous champion.
- The `champion` alias is updated automatically, without a manual approval step.
- Runs are tagged `PROMOTED` before registration and export, so a failure in between can leave MLflow and `models/` out of step.
- Changing the alias does not change the served model. A new export, commit, image build and rollout are needed.

### 6.2 Committed model record

Values from `models/metadata.json`:

| Field | Value |
|---|---|
| Model | Random Forest |
| Registry name | `telecom-churn-classifier` |
| Registry version and alias | 3, `champion` |
| Run ID | `69b0e376aba845268f2f12ae826d6736` |
| AUC / F1 | 0.7889 / 0.5194 |
| P95 latency / size | 29.18 ms / 4178.41 KB |

`README.md` and `MODEL_SELECTION.md` still cite version 2 (the latter with run `4da29b15…`), so they are out of date relative to this record.

The record also differs in format from what the committed `train_mlflow.py` writes. It has `model` and `trained_at`, while the script writes `model_name` and `data_file` and no `trained_at`. The file was therefore produced by a different version of the script or edited afterwards. The team should regenerate it or explain the difference.

`MODEL_SELECTION.md` also reports very low F1 on the two-year contract slice (0.1667 for Random Forest). This is a known model limitation.

## 7. CI pipeline

`.github/workflows/ci.yml` runs on pushes to `main`, pull requests targeting `main`, and manual dispatch. A newer run on the same ref cancels the one in progress.

```mermaid
flowchart LR
    T["Job: test<br/>pytest"] --> B["Build image"]
    G["Job: promotion-gate"] --> B
    subgraph BSP["Job: build-scan-push"]
        B --> S["Smoke test"]
        S --> V["Trivy scan"]
        V --> Q{"Push event<br/>on main?"}
        Q -->|Yes| P["Push to GHCR"]
        Q -->|No| X["Finish without push"]
    end
```

- `test` and `promotion-gate` run independently, and both must pass before `build-scan-push`.
- The smoke test requires successful responses from `/health` and `/predict` and a non-root user. It does not check the predicted values.
- Trivy fails the job on fixable `HIGH` or `CRITICAL` vulnerabilities.

CI does **not** train or register a model, contact MLflow, or deploy to Kubernetes. It is continuous integration with image publishing, not continuous deployment.

## 8. Docker and GHCR workflow

```mermaid
flowchart LR
    REQ["requirements-serve.txt"] --> BLD["Stage 1: builder<br/>virtual environment"]
    BLD --> RUN["Stage 2: runtime<br/>python:3.12-slim"]
    SRC["src/ without src/train/<br/>model.joblib, metadata.json"] --> RUN
    RUN --> IMG["API image<br/>Uvicorn on port 8000"]
```

- The runtime stage applies Debian package upgrades and runs as UID 10001.
- `.dockerignore` keeps training code, tests, scripts, data and documentation out of the build context.
- `MODEL_PATH` is `/app/models/model.joblib`. The image defines a `HEALTHCHECK` on `/health`, which Kubernetes does not use.
- CI publishes `ghcr.io/roaafadel/mlops-project` with the tags `sha-<7-character commit>` and `latest`, only for push events on `main`. A manual dispatch or pull request does not push.
- A local build (`docker build -t telecom-churn-api:local .`) is independent of the GHCR image and may differ from it, because the base tag and Debian packages can change between builds.

## 9. Kubernetes deployment architecture

All deployment steps are **manual**. See the [Runbook](RUNBOOK.md).

```mermaid
flowchart TB
    U["Client"] -->|"node IP and assigned NodePort"| S["Service telecom-churn-api-svc<br/>NodePort, port 8000"]
    subgraph D["Deployment telecom-churn-api (replicas: 2)"]
        P1["Pod 1<br/>container port 8000"]
        P2["Pod 2<br/>container port 8000"]
    end
    S -->|"targetPort 8000"| P1
    S -->|"targetPort 8000"| P2
    K["kubelet"] -.->|"readiness and liveness<br/>GET /health"| D
```

In this diagram the dotted arrow is an automatic health check.

Defined in `k8s/deployment.yaml` and `k8s/service.yaml`:

| Setting | Value |
|---|---|
| Deployment | `telecom-churn-api`, 2 replicas |
| Image | `telecom-churn-api:local`, `imagePullPolicy: Never` |
| Container port | 8000 |
| Model path | `MODEL_PATH=/app/models/model.joblib` |
| CPU request / limit | 250m / 500m |
| Memory request / limit | 256Mi / 512Mi |
| Readiness probe | `GET /health`: delay 5 s, period 10 s, timeout 3 s, 3 failures |
| Liveness probe | `GET /health`: delay 15 s, period 15 s, timeout 3 s, 3 failures |
| Service | `telecom-churn-api-svc`, `NodePort`, port 8000 to target port 8000 |

- The image must already exist on the cluster node, because Kubernetes is told never to pull it. The [Runbook](RUNBOOK.md) documents the manual build and image-loading procedure. The build and Minikube image-loading workflow was verified locally.
- The model is baked into the image, so no volume or model server is used.
- Both probes use the same endpoint. If the model cannot load, Pods are not ready and are also restarted repeatedly.
- The manifests define no namespace, Ingress, TLS, autoscaler, ConfigMap, Secret or explicit `securityContext`. The non-root user comes from the Dockerfile.

`MEMBER4_KUBERNETES.md` reports a successful Minikube deployment, a `200` response from `/predict`, and automatic replacement of a deleted Pod. The Minikube deployment and recovery results were independently reproduced during local verification.

## 10. Prediction request sequence

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Kubernetes Service
    participant A as FastAPI Pod
    participant M as Model pipeline

    Note over A,M: Model is loaded once at application startup
    C->>S: POST /predict (JSON)
    S->>A: Forward to a ready Pod
    A->>A: Validate request body
    alt Invalid input
        A-->>S: 422 validation error
    else Model not loaded
        A-->>S: 503 model not available
    else Valid input and model loaded
        A->>A: Build one-row DataFrame in schema order
        A->>M: predict_proba
        M-->>A: Class probabilities or error
        alt Error or invalid probability
            A-->>S: 500 prediction failed
        else Success
            A-->>S: 200 prediction and churn_probability
        end
    end
    S-->>C: HTTP response
```

A Pod without a model fails its readiness probe, so the Service does not route to it. The `503` response is therefore normally seen when calling the API directly. If no Pod is ready, the client gets a connection failure instead. In a local or Docker run there is no Kubernetes Service.

## 11. API input and output

| Endpoint | Purpose | Responses |
|---|---|---|
| `GET /health` | Model availability | `200` `{"status":"ok","model_loaded":true}`, or `503` |
| `POST /predict` | Churn prediction | `200`, `422`, `503` or `500` |
| `GET /docs`, `/redoc`, `/openapi.json` | FastAPI generated documentation | `200` |

### Request

```json
{
  "tenure_months": 24,
  "monthly_charges": 75.5,
  "support_calls": 2,
  "contract": "one-year",
  "internet_service": "fiber"
}
```

| Field | Rule |
|---|---|
| `tenure_months`, `monthly_charges`, `support_calls` | Finite number, 0 or more |
| `contract` | `month-to-month`, `one-year` or `two-year` |
| `internet_service` | `fiber`, `dsl` or `none` |

All five fields are required, and extra fields are rejected. Validation is not strict about numeric types: the string `"24"`, the boolean `true` and a fractional `support_calls` such as `2.5` are accepted.

### Response

Result for the request above with the committed model:

```json
{"prediction": "No", "churn_probability": 0.4745042619914659}
```

`prediction` is `Yes` when the probability is at least 0.5. Training uses strictly above 0.5 for F1, so the two differ only at exactly 0.5.

Errors from `503` and `500` have the form `{"detail": "<message>"}`. For `422`, `detail` is a list of field errors.

## 12. Verification status

Checked on CachyOS Linux. Local Python environment: 3.14.10. The Docker runtime uses Python 3.12.

| Item | Status |
|---|---|
| `python -m pytest` | Verified: 15 passed, 2 deprecation warnings. The tests use a fake model |
| `python scripts/check_promotion.py` | Verified: passed |
| `/health` and `/predict` with the committed model | Verified in process and earlier over Uvicorn |
| Lenient numeric input handling (section 11) | Verified in process |
| Architecture descriptions | Checked by reading the source, workflow and manifests |
| Docker build, container health, prediction endpoint and image size | Verified locally: build succeeded; container became healthy; GET /health and POST /predict returned 200. Image content size: 169 MB; disk usage: 722 MB |
| GitHub Actions results, Trivy result, GHCR publication | Not verified |
| Kubernetes deployment and recovery | Verified locally on Minikube: 2/2 replicas became Ready; Service health and prediction requests returned 200; a deleted Pod was replaced successfully |
| Model training, MLflow runs and registry | Not verified. Dataset and tracking data are not in the repository |

## 13. Known limitations and missing components

| Item | Status |
|---|---|
| GitOps (mentioned in `README.md` objectives) | Not implemented. No Argo CD, Flux or similar configuration |
| Automated deployment and rollback | Not implemented. CI stops at the GHCR push |
| MLflow server setup (`docker-compose.mlflow.yml`, named in the training script) | File not found |
| Training dataset | Not committed, so training cannot be reproduced from the repository alone. Source and licence are unverified |
| Tests for training and the promotion gate | None |
| Monitoring | `prometheus-client` is a dependency only. No `/metrics` endpoint |
| Drift detection, alerting, automated retraining | Not implemented |
| API authentication and TLS | Not implemented |
| Cloud infrastructure | `.gitignore` mentions `infra/`, but no infrastructure files exist |
| Model quality | `MODEL_SELECTION.md` reports F1 of 0.1667 on the two-year contract slice |
| Project documents | README.md, architecture.md, RUNBOOK.md and COST.md are maintained at the repository root |

### Documentation inconsistencies

| Inconsistency | Detail |
|---|---|
| Registry version | `README.md` and `MODEL_SELECTION.md` say 2; `models/metadata.json` says 3 |
| Run ID and latency | `MODEL_SELECTION.md` cites run `4da29b15…` and 28.16 ms (also in `README.md`); metadata has `69b0e376…` and 29.18 ms |
| Metadata format | Differs from what the committed training script writes (section 6.2) |
| Dataset documentation in `README.md` | Documents the expected `data/raw/telecom_churn.csv` path, but the dataset itself is not committed |
