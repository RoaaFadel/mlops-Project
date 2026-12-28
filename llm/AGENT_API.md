# Agent API (Project Part 2, Member 2)

The agent as a service: **one HTTP request goes from the question to the answer**, with the Part 1 churn model as its tool.

```
client ──POST /ask──► agent-api (namespace agent)
                        1. guardrails      (llm/guardrails.py: size, PII, prompt injection)  ── blocked? refuse, no LLM call
                        2. retrieve        (llm/retrieval.py: TF-IDF over llm/docs/*.md)
                        3. LLM             ──► ollama-proxy.llm.svc ──► Ollama (qwen2.5:3b)
                        4. tool (if asked) ──► churn-api.churn.svc /predict   (Part 1 model)
                        5. answer + sources + tool calls + latency
```

The agent is **RAG + tool calling**: it answers plan and policy questions from the documents, and calls
`predict_churn` only when the question explicitly asks whether a customer will leave (`asks_for_churn_prediction` in `llm/agent.py`).

## Files

| File | What it does |
|---|---|
| `llm/api.py` | FastAPI service: `POST /ask`, `/health`, `/ready`, `/metrics` |
| `llm/tests/test_api.py` | 14 tests with a fake LLM (no model, no network) |
| `llm/Dockerfile.agent` | Multi-stage, slim, non-root image (same practices as Part 1) |
| `requirements-agent.txt` | Pinned runtime dependencies |
| `deploy/agent/` | Namespace, ConfigMap, Deployment, Service (Kustomize) |
| `deploy/argocd/agent-application.yaml` | Argo CD Application: GitOps for `deploy/agent` |
| `.github/workflows/agent.yml` | CI: tests → build → smoke test → Trivy → push to GHCR |

## Endpoints

| Endpoint | Answer |
|---|---|
| `POST /ask` `{"question": "..."}` | `answer`, `sources`, `tool_calls`, `refused`, `model`, `latency_ms` |
| `GET /health` | Liveness, used by the Kubernetes probes. Does **not** check the LLM, so a slow model never restarts the pod |
| `GET /ready` | Dependency check: `{"llm": true, "churn_api": true}`; 503 when the LLM is unreachable |
| `GET /metrics` | `agent_requests_total{outcome}`, `agent_request_latency_seconds`, `agent_tool_calls_total{tool,status}`, `agent_refusals_total{reason}` |

Errors are handled, not crashed on: LLM down → **503** with a clear message; churn API down → the tool returns an
error to the LLM and the agent still answers; bad input → **422**.

## Run it

**Laptop** (Ollama on :11434 or the gateway on :8001, churn API port-forwarded to :8080):

```bash
pip install -r requirements-agent.txt
LLM_BASE_URL=http://localhost:8001/v1 CHURN_API_URL=http://localhost:8080 uvicorn llm.api:app --port 8090
curl -s localhost:8090/ask -H 'Content-Type: application/json' -d '{"question":"How much does Fiber 100 cost?"}'
```

**minikube** (needs the churn-api and ollama-llm Argo CD apps already synced):

```bash
kubectl apply -f deploy/argocd/agent-application.yaml       # Argo CD creates namespace agent and syncs deploy/agent
kubectl -n agent rollout status deploy/agent-api
kubectl -n agent port-forward svc/agent-api 8090:80
curl -s localhost:8090/ready
curl -s localhost:8090/ask -H 'Content-Type: application/json' \
  -d '{"question":"Will a customer with 5 months tenure, 89.9 charges, month-to-month, fiber, 3 support calls leave?"}'
```

The GHCR package `mlops-project-agent` must be public (or add an imagePullSecret) so minikube can pull it.

**Tracing:** set `MLFLOW_TRACKING_URI` (and install `mlflow`) and every request is one MLflow trace: agent → retriever → LLM → tool.

## Decisions and trade-offs

- **Ollama, not vLLM:** vLLM on CPU is slow and heavy; Ollama runs a small quantised model on a laptop CPU.
- **Sync endpoint (`def`, not `async def`):** the OpenAI client and `urllib` are blocking; FastAPI runs a `def` endpoint in a
  thread pool, so one slow LLM call does not freeze other requests.
- **`LLM_TIMEOUT=120`, `max_retries=1`:** a small model on CPU can take tens of seconds; without a timeout a stuck call holds a worker forever.
- **Liveness ≠ dependencies:** if probes checked the LLM, an LLM outage would restart every agent pod (a cascading failure).
- **Tool only on explicit churn questions:** stops the model from calling the tool (and inventing customer data) for price questions.
- **Config in a ConfigMap:** switching the model or the LLM address is one Git commit, and Argo CD rolls it out.
