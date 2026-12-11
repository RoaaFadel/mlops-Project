# syntax=docker/dockerfile:1
# Telecom churn API: multi-stage build, slim pinned base, non-root user.

ARG PYTHON_VERSION=3.12

# ---------- Stage 1: install dependencies into a virtualenv ----------
FROM python:${PYTHON_VERSION}-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

WORKDIR /build
# Copy only the requirements first so this layer stays cached
# until the dependencies actually change.
COPY requirements-serve.txt .
RUN pip install -r requirements-serve.txt

# ---------- Stage 2: small runtime image ----------
FROM python:${PYTHON_VERSION}-slim AS runtime

LABEL org.opencontainers.image.title="telecom-churn-api" \
      org.opencontainers.image.description="FastAPI service for telecom customer churn prediction" \
      org.opencontainers.image.source="https://github.com/RoaaFadel/mlops-Project"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    MODEL_PATH=/app/models/model.joblib

# Apply Debian security updates (fixes the glibc/openssl/zstd CVEs Trivy flagged
# in the base image), then run as an unprivileged user, never as root
RUN apt-get update && \
    apt-get upgrade -y --no-install-recommends && \
    rm -rf /var/lib/apt/lists/* && \
    groupadd --gid 10001 app && \
    useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app src/ ./src/
# The promoted model produced by the MLflow pipeline (python -m src.train.train_mlflow)
COPY --chown=app:app models/model.joblib models/metadata.json ./models/

USER 10001

EXPOSE 8000

# slim images have no curl, so the health check uses Python itself
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
  CMD python -c "import sys,urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"

CMD ["uvicorn", "src.app.main:app", "--host", "0.0.0.0", "--port", "8000"]
