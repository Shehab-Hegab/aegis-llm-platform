# Runbook

## Start the local mock profile

```powershell
$env:PYTHONPATH = "."
python -m uvicorn aegis.api.app:app --host 127.0.0.1 --port 8000
```

UI: `http://127.0.0.1:8000/`. API docs: `/docs`. Metrics: `/metrics`.
Optional full stack: `docker compose up --build` (Docker required; not installed
on the assessment host).

## Common commands

```powershell
# health
curl.exe http://127.0.0.1:8000/health

# a governed request
curl.exe -X POST http://127.0.0.1:8000/v1/chat/completions `
  -H "X-API-Key: aegis-client-demo" -H "Content-Type: application/json" `
  -d '{"prompt":"Synthetic prompt","data_classification":"PUBLIC","routing_strategy":"balanced"}'

# deterministic demo traffic + evidence
python scripts/seed_demo.py

# benchmark and charts
python benchmarks/runner.py --label baseline --strategy highest_capability --requests 40 --concurrency 4
python benchmarks/runner.py --label tuned --strategy lowest_latency --requests 40 --concurrency 4
python scripts/make_charts.py

# tests and validation
python -m pytest -q
python -m ruff check aegis tests
python -m mypy aegis --ignore-missing-imports
python scripts/validate_repo.py
```

## Troubleshooting

| Symptom | Check |
| --- | --- |
| 401 | `X-API-Key` missing/invalid; demo keys listed in `.env.example` |
| 422 `NO_SAFE_FALLBACK` | All eligible deployments failed; inspect `/reliability/state` and audit events |
| 422 `TENANT_CLASS_DENIED` | Tenant/class mismatch in `policies/tenants.yaml` |
| No metrics in Grafana | Prometheus target `aegis-api:8000` must be UP inside Docker network |
| Model disabled after a test | `POST /models/{id}/enable` with admin key |
| Stale Model Garden state | Delete `evidence/registry_snapshot.json` to reload the YAML seed |

## Stopping

Stop the uvicorn process; `docker compose down` for the container stack.