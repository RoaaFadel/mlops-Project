# Part 4 — SLO, Model Drift, and Token Usage Scope

## 1. Service Level Objectives (SLOs) — `telecom-churn-api`

| Indicator | Target (30d Window) | Prometheus Signal | Alert / Burn Guidance |
| :--- | :--- | :--- | :--- |
| **Availability** | `>= 99.5%` successful responses | `http_requests_total{status!~"5.."}` | Page/warn if 5xx ratio exceeds `0.5%` over 5m |
| **Latency (p95)** | `<= 300 ms` on `POST /predict` | `http_request_duration_seconds_bucket` | Investigate if p95 `> 300 ms` for 10m |
| **Latency (p99)** | `<= 800 ms` on `POST /predict` | `http_request_duration_seconds_bucket` | Correlate spikes with `X-Trace-Id` and `tool_call` spans |
| **Fault Traceability** | `100%` of `503`/`500` responses echo `X-Trace-Id` | Response header + `ai381.tracing` logs | Cross-check against `docs/part4-fault-injection.md` |

## 2. Model Drift Monitoring

- **Data / Feature Drift:** Track Population Stability Index (PSI) per feature against the training baseline:
  - `< 0.10`: No significant drift.
  - `0.10 - 0.25`: Moderate drift — monitor and schedule retraining review.
  - `> 0.25`: Severe drift — trigger alert and hold automated model promotion.
- **Prediction / Label Drift:** Monitor rolling mean of `churn_probability` and class balance (`1` vs `0`) on `/predict` logs, and tie anomalies to `X-Trace-Id` for payload inspection.

## 3. Token Usage Applicability

- **Current Scope (N/A):** `telecom-churn-api` serves a tabular classification model (`predict_proba`) and does not invoke an LLM completion endpoint, so prompt/completion token counters are not applicable to `/predict`.
- **Future LLM Gateway Scope:** If an LLM-backed explanation or summarization route is added later, record `prompt_tokens`, `completion_tokens`, and `total_tokens` attached to the active `trace_id` from `src/app/tracing.py`.
