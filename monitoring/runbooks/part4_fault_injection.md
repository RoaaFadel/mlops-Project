# Part 4 Fault Injection Runbook

1. Start port-forward for ollama-proxy on localhost:8004 (kubectl port-forward -n llm svc/ollama-proxy 8004:80).
2. Start Prometheus and Grafana (docker compose -f monitoring/docker-compose.yml up -d).
3. Run python3 scripts/fault_injection_part4.py to record baseline X-Trace-Id checks.
4. Stop or scale down ollama-proxy to trigger AI381LLMProxyDown and verify alerts in Prometheus/Grafana.
5. Restore ollama-proxy and capture recovery screenshots.
