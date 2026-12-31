# AI381 - Part 4 Observability & Monitoring Report

- **Branch:** `feature/part4-observability`
- **Stack Status:** `ai381-prometheus` (:9090, Healthy) and `ai381-grafana` (:3000, v13.4.1)
- **Live Targets Snapshot:** `churn_api` = `up`, `agent_api` = `down` (:8001 connection refused), `ollama_proxy` = `down` (:8004 connection refused / fault-injection baseline)
- **Core Module:** `monitoring/part4_observability.py`
- **Metrics & Alerts:** `monitoring/prometheus/prometheus.yml`, `monitoring/alerts/ai381_alerts.yml`
- **Dashboard:** `monitoring/grafana/dashboards/ai381_part4_observability.json`
- **Fault Injection:** `scripts/fault_injection_part4.py`, `monitoring/runbooks/part4_fault_injection.md`
- **Tests:** `tests/test_part4_observability.py`
