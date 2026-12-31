import time
import uuid
from contextlib import contextmanager
from prometheus_client import Counter, Histogram

TRACE_SPANS = Counter("ai381_trace_spans_total", "Total trace spans recorded", ["stage", "status"])
STAGE_DURATION = Histogram("ai381_stage_duration_seconds", "Latency per pipeline stage", ["stage"])
LLM_TOKENS = Counter("ai381_llm_tokens_total", "LLM token usage", ["model", "direction"])
CHURN_PROBA = Histogram("ai381_churn_probability", "Predicted churn probability distribution", buckets=[0.1,0.2,0.3,0.4,0.5,0.6,0.7,0.8,0.9,1.0])
TOOL_CALLS = Counter("ai381_tool_calls_total", "Agent tool calls count", ["tool", "status"])

def new_trace_id() -> str:
    return uuid.uuid4().hex

@contextmanager
def trace_span(stage: str, trace_id: str | None = None):
    tid = trace_id or new_trace_id()
    start = time.perf_counter()
    status = "ok"
    try:
        yield tid
    except Exception:
        status = "error"
        raise
    finally:
        STAGE_DURATION.labels(stage=stage).observe(time.perf_counter() - start)
        TRACE_SPANS.labels(stage=stage, status=status).inc()

def record_llm_usage(model: str, prompt_tokens: int, completion_tokens: int) -> None:
    LLM_TOKENS.labels(model=model, direction="prompt").inc(prompt_tokens)
    LLM_TOKENS.labels(model=model, direction="completion").inc(completion_tokens)

def record_tool_call(tool: str, status: str) -> None:
    TOOL_CALLS.labels(tool=tool, status=status).inc()

def record_churn_prediction(probability: float) -> None:
    CHURN_PROBA.observe(probability)
