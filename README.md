# AI381 – MLOps Project
## Production-Grade ML Service: Customer Churn Prediction

**Course:** AI381 – Machine Learning Operations  
**University:** Jordan University of Science and Technology (JUST)  
**Instructor:** Dr. Tariq Al-Omari  
**Semester:** Fall 2026/27

## Project Overview

This project develops a production-oriented machine learning service for predicting customer churn.

The project applies MLOps practices across the machine learning lifecycle, including data preparation, model training, experiment tracking, model evaluation, model promotion, versioning, API integration, automated testing, containerization, and deployment.

## Project Objectives

- Build a machine learning model for customer churn prediction.
- Track experiments and model artifacts using MLflow.
- Evaluate and compare candidate models.
- Apply a quality-based model promotion gate.
- Manage model versions using MLflow Model Registry.
- Integrate the selected model with a FastAPI service.
- Automate testing and delivery through CI.
- Prepare containerized deployment and GitOps configuration.

## Machine Learning Pipeline

The model development workflow includes:

1. Load and inspect the customer churn dataset.
2. Prepare numerical and categorical features.
3. Train and compare multiple classification models.
4. Track parameters, metrics, and artifacts using MLflow.
5. Evaluate models using AUC, F1-score, latency, and model size.
6. Apply a promotion gate to select an eligible model.
7. Register the selected model and manage its version and alias.

### Candidate Models

- Logistic Regression
- Random Forest
- Gradient Boosting

### Model Selection

The current selected model is **Random Forest**.

| Metric | Result |
|---|---:|
| AUC | 0.7889 |
| F1-score | 0.5194 |
| P95 Latency | 28.16 ms |
| Model Size | 4178.41 KB |

The model passed the configured promotion gate with a minimum AUC threshold of 0.70.

### MLflow Model Registry

- Registered model: `telecom-churn-classifier`
- Current version: `2`
- Alias: `champion`

## Dataset

The current training workflow uses:

`data/raw/telecom_churn.csv`

The dataset contains 3,000 records and 10 columns. Dataset source, collection date, and license should be documented and verified by the project team before final release.

## Project Structure

```text
.
├── data/
│   └── raw/
├── models/
├── src/
│   ├── app/
│   └── train/
├── tests/
├── scripts/
├── MODEL_SELECTION.md
├── README.md
├── requirements.txt
└── Dockerfile
```

## Running the Project

Create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Run the MLflow training pipeline:

```bash
python -m src.train.train_mlflow
```

Run the API:

```bash
uvicorn src.app.main:app --host 0.0.0.0 --port 8000
```

The API provides health and prediction endpoints. Refer to the application implementation for the exact request schema.

## Team Responsibilities and Integration

The project is divided among team members. The machine learning pipeline covers model training, experiment tracking, evaluation, promotion, and versioning. It must be integrated with the API, testing, CI, and deployment components.

## Project Documentation

Additional project documentation includes:

- `MODEL_SELECTION.md` – candidate model comparison and selection rationale.
- Runbook – operational instructions.
- Architecture diagram – system components and interactions.
- `COST.md` – deployment cost considerations.

## Project Status

This repository is developed as a team project. Final completion depends on successful integration and verification of all required components, including testing, CI, and deployment.
