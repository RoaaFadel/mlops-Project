# AI381 -- MLOps Project: Telecom Customer Churn Prediction

**Course:** AI381 -- Machine Learning Operations\
**University:** Jordan University of Science and Technology (JUST)\
**Semester:** Fall 2026/27

## 1. Project Overview

This project implements a production-oriented machine learning service
that predicts whether a telecom customer is likely to churn. It
demonstrates an end-to-end MLOps workflow covering model training,
experiment tracking, model evaluation, a promotion gate, API serving,
automated testing, containerization, and local Kubernetes deployment.

The serving application does not connect to MLflow at prediction time.
Instead, the exported model artifact, `models/model.joblib`, is the
handover point between the training workflow and the API.

## 2. System Architecture

The project has four main parts:

1.  **Training and model selection (manual):**
    `src/train/train_mlflow.py` trains candidate pipelines, logs
    experiments to MLflow, selects and registers a model, and exports
    the serving artifacts to `models/`.
2.  **Model serving:** The FastAPI application in `src/app/main.py`
    loads `models/model.joblib` and exposes `/health` and `/predict`.
3.  **Continuous integration and image delivery:** GitHub Actions runs
    the configured checks, builds the Docker image, performs a Trivy
    scan and smoke test, and pushes the image to GitHub Container
    Registry (GHCR) on pushes to `main`.
4.  **Local Kubernetes deployment (manual):** Kubernetes manifests in
    `k8s/` describe the API deployment for Minikube.

See [architecture.md](architecture.md) for the architecture diagram and
component details.

## 3. Prerequisites and Installation

### Prerequisites

-   Python 3.12
-   Git
-   `curl` (for checking the API)
-   Docker (for container builds and local Kubernetes with the Docker
    driver)
-   Minikube and `kubectl` (for the Kubernetes deployment)
-   An MLflow installation (for the manual training workflow)

### Clone the repository

``` bash
git clone https://github.com/RoaaFadel/mlops-Project.git
cd mlops-Project
```

Python 3.12 is the target runtime used by the Docker image.
Local development may use a different compatible Python version.

### Create and activate a virtual environment

**Bash:**

``` bash
python3.12 -m venv .venv
source .venv/bin/activate
```

**Fish shell (CachyOS default setup used by some team members):**

``` fish
python3.12 -m venv .venv
source .venv/bin/activate.fish
```

### Install development dependencies

``` bash
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
```

## 4. Run the API Locally

From the repository root, activate the virtual environment and run:

``` bash
uvicorn src.app.main:app --host 127.0.0.1 --port 8000
```

Open the interactive API documentation at:

-   Swagger UI: <http://localhost:8000/docs>
-   ReDoc: <http://localhost:8000/redoc>

The API loads the model from `models/model.joblib` by default. Set
`MODEL_PATH` if a different model artifact path is required.

## 5. API Endpoints

### `GET /health`

Checks whether the application and model are ready. A successful
response is:

``` json
{
  "status": "ok",
  "model_loaded": true
}
```

The service returns HTTP `503` when the model is not loaded.

### `POST /predict`

Example request:

``` json
{
  "tenure_months": 12,
  "monthly_charges": 75,
  "support_calls": 2,
  "contract": "month-to-month",
  "internet_service": "fiber"
}
```

Example response:

``` json
{
  "prediction": "Yes",
  "churn_probability": 0.6938379215004828
}
```

The response above is an example output, not a guaranteed result for
every model artifact or input. Invalid request data is rejected by
FastAPI/Pydantic validation.

## 6. Tests, Promotion Gate, and MLflow Training

### Run the test suite

``` bash
python -m pytest -v
```

The project documentation reports **15 passing tests**. The API tests
use a fake model, so this test result does not by itself verify a
production model artifact or a live MLflow server.

### Run the promotion gate

``` bash
python scripts/check_promotion.py models/metadata.json
```

The gate checks the exported model metadata against the project's
configured promotion criteria.

### Run MLflow training (manual)

The training workflow requires the dataset at:

``` text
data/raw/telecom_churn.csv
```

The dataset is not committed to the repository. Obtain and place the
authorized dataset at that path before running training.

Start the MLflow tracking server in one terminal:

``` bash
mlflow server --host 127.0.0.1 --port 5000
```

In another terminal, from the repository root and with the virtual
environment activated, run:

``` bash
GIT_SHA=$(git rev-parse HEAD) python -m src.train.train_mlflow
```

Training is a manual workflow; the CI pipeline does not train models or
connect to MLflow.

## 7. Docker Build and Run

Build the local image:

``` bash
docker build -t telecom-churn-api:local .
```

Run the container:

``` bash
docker run -d --name telecom-churn-api-test -p 8000:8000 telecom-churn-api:local
```

Check the service:

``` bash
curl http://localhost:8000/health
```

Stop and remove the container when finished:

``` bash
docker stop telecom-churn-api-test
docker rm telecom-churn-api-test
```

## 8. Minikube Deployment (Manual)

The Kubernetes manifests are intended for the project's local Minikube
workflow. They use the local image name `telecom-churn-api:local` and
`imagePullPolicy: Never`; this is not a cloud deployment configuration.

Build the image first, then start Minikube:

``` bash
docker build -t telecom-churn-api:local .
minikube start --driver=docker
```

Load the image into Minikube:

``` bash
minikube image load telecom-churn-api:local
```

Apply the manifests:

``` bash
minikube kubectl -- apply -f k8s/
```

Wait for the deployment rollout:

``` bash
minikube kubectl -- rollout status deployment/telecom-churn-api --timeout=180s
```

Get the service URL:

``` bash
minikube service telecom-churn-api-svc --url
```

Use the returned URL to access the API endpoints. Deployment and image
loading are manual steps.

## 9. CI Pipeline and GHCR

The GitHub Actions workflow is located at `.github/workflows/ci.yml`.
According to the project configuration, it runs for pushes and pull
requests targeting `main`.

The workflow includes:

-   Automated tests.
-   The model promotion gate.
-   Docker image build.
-   Trivy image security scan.
-   Container smoke test.
-   Push to GHCR on pushes to `main` only.

The workflow configuration has been reviewed and the promotion gate
has been run locally. A successful GitHub Actions run and GHCR package
publication have not yet been independently verified.

The CI workflow does **not** train a model, connect to MLflow, or deploy
to Kubernetes. GHCR image publication is separate from the current
Minikube deployment, which uses the locally loaded image
`telecom-churn-api:local`.

## 10. Project Documentation

-   [Architecture](architecture.md) -- system design, architecture
    diagram, and component responsibilities.
-   [Runbook](RUNBOOK.md) -- operational procedures and troubleshooting.
-   [Cost analysis](COST.md) -- cost assumptions, local resource
    requests, and potential cloud-cost considerations.

## 11. Known Limitations and Out of Scope

-   **GitOps:** Not implemented. The repository does not include Argo
    CD, Flux, or an equivalent GitOps controller configuration.
-   **Automated Kubernetes deployment and rollback:** Not implemented.
    CI ends with image delivery to GHCR; Minikube deployment is
    performed manually.
-   **Cloud infrastructure:** No cloud deployment is currently
    configured. The documented Kubernetes workflow is local Minikube.
-   **Monitoring:** A `/metrics` endpoint is not implemented. The
    presence of `prometheus-client` in a dependency file does not mean
    that metrics collection is configured.
-   **API security:** Authentication and TLS are not implemented in the
    current service configuration.
-   **Training data:** The dataset is not committed to the repository
    and must be supplied separately for model training.

For operational commands and troubleshooting, consult
[RUNBOOK.md](RUNBOOK.md). For implementation details and architecture
limitations, consult [architecture.md](architecture.md).

## 12. Lab 6: LLM Deployment and GitOps

### Architecture

The project uses Qwen 2.5 3B through Ollama as its local LLM.

Due to limited laptop memory, Ollama runs in an existing Docker container outside Minikube. Kubernetes and Argo CD manage the LLM access layer through an NGINX proxy.

The architecture works as follows:

1. Ollama runs in Docker and serves Qwen 2.5 3B on port 8003.
2. Minikube hosts an NGINX proxy in the `llm` namespace.
3. The proxy forwards requests to the Ollama host endpoint.
4. A Kubernetes ClusterIP Service exposes the proxy.
5. Argo CD manages the proxy resources from `deploy/llm`.

### GitOps configuration

- Argo CD Application: `ollama-llm`
- Git branch: `lab6`
- Manifest directory: `deploy/llm`
- Kubernetes namespace: `llm`
- Deployment: `ollama-proxy`
- Service: `ollama-proxy`
- Model: `qwen2.5:3b`

The Argo CD application uses automated synchronization, pruning, and self-healing.

### Accessing the LLM

The local OpenAI-compatible endpoint is:

`http://localhost:8004/v1`

Start the Ollama Docker container and load the model before using the endpoint. Start the Kubernetes port-forward with:

`kubectl port-forward -n llm svc/ollama-proxy 8004:80`

Configure the agent with:

`LLM_BASE_URL=http://localhost:8004/v1`

### Verification

The following checks were completed successfully:

- Ollama model available: Qwen 2.5 3B.
- Minikube host connectivity: successful.
- Kubernetes proxy pod: 1/1 Running.
- Argo CD synchronization: Synced.
- Argo CD health: Healthy.
- Model listing through Kubernetes: successful.
- Chat completion through Kubernetes: successful.

A test request through the Kubernetes proxy returned: `Kubernetes LLM is working.`

### Resource trade-off

Running the 3B model inside Minikube would put excessive pressure on the laptop's available memory. Running Ollama in a separate Docker container avoids that additional Kubernetes workload.

The trade-off is that the Ollama container must be running and reachable by Minikube.

