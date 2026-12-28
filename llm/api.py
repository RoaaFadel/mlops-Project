"""Project Part 2 (Member 2, the agent): the agent as a web service.

One HTTP request goes all the way from the question to the answer:

    POST /ask  ->  guardrails  ->  retrieve documents  ->  LLM (Ollama, through the ollama-proxy in the llm namespace)
                                                             |
                                                             +--> tool predict_churn -> Part 1 churn-api /predict
               <-  answer + sources + tool calls + latency

Endpoints
  POST /ask      {"question": "..."}  -> the agent's answer
  GET  /health   liveness: the process is up (used by the Kubernetes probes)
  GET  /ready    dependency check: can we reach the LLM and the churn API? (503 if the LLM is down)
  GET  /metrics  Prometheus metrics for Member 4's dashboard

Settings (environment variables, set by deploy/agent/configmap.yaml in the cluster)
  LLM_BASE_URL   default http://localhost:8001/v1
  LLM_MODEL      default qwen2.5:3b (see llm/settings.py)
  CHURN_API_URL  default http://localhost:8080
  LLM_TIMEOUT    seconds to wait for one LLM call, default 120 (a small model on CPU is slow)
  MLFLOW_TRACKING_URI  optional: when set, every request is traced in MLflow (guardrails, retrieval, LLM, tool)

Run on your laptop:
    uvicorn llm.api:app --port 8090
    curl -s localhost:8090/ask -H 'Content-Type: application/json' -d '{"question":"How much does Fiber 100 cost?"}'
"""

import logging
import os
import time
import urllib.request
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, ConfigDict, Field

from llm import agent, settings

logger = logging.getLogger("agent-api")

# ---------- metrics: what Member 4 puts on the Grafana dashboard ----------
AGENT_REQUESTS = Counter(
    "agent_requests_total", "Questions handled by the agent, by outcome", ["outcome"]  # answered | refused | error
)
AGENT_LATENCY = Histogram(
    "agent_request_latency_seconds", "Time from question to answer (whole agent loop)",
    buckets=(0.1, 0.5, 1, 2.5, 5, 10, 20, 30, 60, 120, float("inf")),
)
AGENT_TOOL_CALLS = Counter(
    "agent_tool_calls_total", "Tool calls made by the agent", ["tool", "status"]  # status: ok | error
)
AGENT_REFUSALS = Counter("agent_refusals_total", "Questions blocked by the guardrails", ["reason"])


# ---------- request and response shapes ----------
class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The guardrail's own limit (600 characters) gives a polite refusal; this hard limit only stops abuse.
    question: str = Field(min_length=1, max_length=4000)


class ToolCall(BaseModel):
    name: str
    arguments: dict
    result: dict


class AskResponse(BaseModel):
    answer: str
    sources: list[str]
    tool_calls: list[ToolCall]
    refused: str | None = None
    model: str
    latency_ms: int


def make_client():
    """The OpenAI-compatible client for Ollama, with a timeout so a stuck LLM cannot hold a request forever."""
    from openai import OpenAI

    return OpenAI(
        base_url=os.getenv("LLM_BASE_URL", "http://localhost:8001/v1"),
        api_key=os.getenv("LLM_API_KEY", "none"),
        timeout=float(os.getenv("LLM_TIMEOUT", "120")),
        max_retries=1,
    )


def _reachable(url: str, timeout: float = 2.0) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.status < 500
    except Exception:  # noqa: BLE001 - any failure means "not reachable"
        return False


@asynccontextmanager
async def lifespan(application: FastAPI):
    if os.getenv("MLFLOW_TRACKING_URI"):
        try:
            agent.setup_tracing(os.getenv("MLFLOW_EXPERIMENT", "part2-agent"))
            logger.info("MLflow tracing on")
        except Exception:  # noqa: BLE001 - tracing must never stop the service
            logger.exception("MLflow tracing could not start; serving without it")
    yield


def create_app(client=None) -> FastAPI:
    """client: pass a fake LLM client in the tests; None means the real one (created on first use)."""
    application = FastAPI(
        title="Wadi Telecom Agent API",
        description="RAG + tool-calling agent. Its tool is the Part 1 churn model.",
        version="1.0.0",
        lifespan=lifespan,
    )
    application.state.client = client

    def get_client():
        if application.state.client is None:
            application.state.client = make_client()
        return application.state.client

    @application.get("/health")
    def health():
        return {"status": "ok"}

    @application.get("/ready")
    def ready():
        llm_url = os.getenv("LLM_BASE_URL", "http://localhost:8001/v1").rstrip("/") + "/models"
        churn_url = os.getenv("CHURN_API_URL", "http://localhost:8080").rstrip("/") + "/health"
        status = {"llm": _reachable(llm_url), "churn_api": _reachable(churn_url)}
        if not status["llm"]:  # without the LLM nothing works; without the churn API only tool questions fail
            raise HTTPException(status_code=503, detail=status)
        return {"status": "ok", **status}

    @application.get("/metrics")
    def metrics():
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @application.post("/ask", response_model=AskResponse)
    def ask(payload: AskRequest, request: Request):
        # A plain "def": FastAPI runs it in a worker thread, so one slow LLM call does not block other requests.
        model = settings.model()
        start = time.perf_counter()
        try:
            out = agent.answer(payload.question, client=get_client(), model=model)
        except Exception as exc:  # LLM down, timeout, bad reply: a clear 503 instead of a stack trace
            AGENT_REQUESTS.labels(outcome="error").inc()
            logger.exception("Agent failed")
            raise HTTPException(status_code=503, detail=f"The language model is not available: {type(exc).__name__}") from exc
        finally:
            AGENT_LATENCY.observe(time.perf_counter() - start)

        for call in out.get("tool_calls", []):
            AGENT_TOOL_CALLS.labels(tool=call["name"], status="error" if "error" in call["result"] else "ok").inc()
        if out.get("refused"):
            AGENT_REQUESTS.labels(outcome="refused").inc()
            AGENT_REFUSALS.labels(reason=out["refused"].split(" (")[0]).inc()
        else:
            AGENT_REQUESTS.labels(outcome="answered").inc()

        return AskResponse(
            answer=out["answer"],
            sources=out.get("sources", []),
            tool_calls=out.get("tool_calls", []),
            refused=out.get("refused"),
            model=model,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )

    return application


app = create_app()
