# Part 4 — Fault Injection & Tracing Verification

## Scenarios

1. **Missing or Unloaded Model (`503`)**
   - Start the FastAPI app with an invalid `MODEL_PATH` so `request.app.state.model` is `None`.
   - Call `GET /health` and `POST /predict` with a custom `X-Trace-Id` header.
   - Verify HTTP `503`, `X-Trace-Id` echoed in the response headers, and `http_requests_total{path="/predict",status="503"}` incremented on `/metrics`.

2. **Inference Failure (`500`)**
   - Inject a model whose `predict_proba` raises an exception (or returns out-of-range probabilities).
   - Call `POST /predict` with `X-Trace-Id: trace-fault-500`.
   - Verify HTTP `500`, `X-Trace-Id` echoed in the response headers, `status="error"` on the `tool_call` span in `ai381.tracing` logs, and `http_requests_total{path="/predict",status="500"}` reflected in Prometheus/Grafana snapshots.
