# Interview / CV readiness matrix

Evaluated 2026-11-29 against the running system, with commands and evidence.
`VERIFIED` means executed here and reproducible; `PARTIAL` means the artefact is
real but the full environment was unavailable; `NOT VERIFIED` means do not claim
it in an interview.

| # | Criterion | Status | Command / evidence | What it proves or what is missing |
| --- | --- | --- | --- | --- |
| 1 | Run Gateway and send a real request | **VERIFIED** | `litellm --config config/litellm.generated.yaml --port 4000` + `POST /v1/chat/completions` with `Authorization: Bearer aegis-gateway-master`; `evidence/readiness_checks.json` | Real LiteLLM proxy 1.81.10 → Aegis API → model response. Two config defects were found and fixed during this test (Redis cache default, invalid `model_info.tier`). Note: requests must include `max_tokens` with this LiteLLM build. |
| 2 | Run vLLM on a suitable environment | **NOT VERIFIED** | `docs/environment_assessment.md`, `deployment/kubernetes/70-vllm-gpu-example.yaml` | Host has GTX 1650 4 GB and Windows; vLLM requires a compatible Linux/CUDA host. Adapter + manifests + metric names are ready; no real inference is claimed. |
| 3 | Route requests between two models | **VERIFIED** | `scripts/readiness_check.py` → `routing_between_two_models` | Two explicit model requests returned `onprem-qwen25-3b` and `onprem-llama31-8b` through the real API. |
| 4 | Test failure of one model | **VERIFIED** | `scripts/readiness_check.py` → `model_failure_test`; `evidence/demo_run.json` | Injected `error` on `mock-echo`; request succeeded via policy-approved fallback `mock-slow` with `fallback_used=true`. |
| 5 | Prevent unauthorised routing of sensitive data | **VERIFIED** | `scripts/readiness_check.py` → `sensitive_routing_blocked`; `tests/test_policy.py` | RESTRICTED request from retail tenant → HTTP 422 `TENANT_CLASS_DENIED`, fail closed, no provider call. |
| 6 | Show metrics on Grafana | **VERIFIED** | `scripts/capture_observability.py`, `scripts/capture_grafana.py`; `evidence/screenshots/09-prometheus-targets.png`, `10-grafana-dashboard.png` | Prometheus 2.54.1 scraped `aegis-api` (1/1 UP); Grafana 11.2.0 provisioned the dashboard and rendered real stat + time-series panels. This was done with local binaries because Docker is unavailable. |
| 7 | Run services with Docker | **PARTIAL** | `evidence/compose_config.yaml` from `docker-compose v2.29.7 config` | Compose file parses and interpolates correctly. `docker compose up` was **not** run: no Docker daemon on this host. Do not claim containers were started here. |
| 8 | Deploy a demo to Kubernetes | **PARTIAL** | `evidence/kubernetes_validation.txt` from `kubeconform -strict` | 9 resources in 8 files validated against Kubernetes schemas. No cluster exists here, so `kubectl apply` to a live cluster was **not** performed. |
| 9 | Present benchmark and explain results | **VERIFIED** | `evidence/benchmark_reports/*.json` + `.csv`, `evidence/charts/*.svg`, README §11 | 40/40 successful requests in both configurations; p95 36.48 ms (baseline) vs 18.69 ms (tuned), measured over real HTTP with simulated inference and documented limitations. |
| 10 | Explain every part of the code and architecture yourself | **PREPARE** | `docs/architecture/system_design.md`, `docs/interview/technical_questions.md`, `docs/interview/project_walkthrough.md`, `docs/quality/qa_report.md` | Material exists, but only you can demonstrate it. Rehearse the 5–8 minute walkthrough and be able to explain policy → routing → dispatcher → metrics without notes. |

## Summary for an honest interview answer

- **Can demonstrate live here:** gateway request, two-model routing, failure/fallback,
  residency block, Prometheus + Grafana, benchmark interpretation.
- **Ready but needs external infrastructure:** real vLLM on GPU, `docker compose up`,
  `kubectl apply` to a cluster, live AWS/Azure integrations.
- **Never claim:** that the GTX 1650 ran vLLM, that containers were started locally,
  or that a Kubernetes deployment was applied.

## Extra defects found while running this checklist

1. `POST /v1/chat/completions` only accepted `X-API-Key`; added `Authorization: Bearer`
   so OpenAI-compatible gateways can call Aegis (3 new tests).
2. Generated LiteLLM config had `cache: true` without Redis → proxy failed to start.
3. Generated config used `model_info.tier: capability-N`; LiteLLM accepts only
   `free`/`paid`, so every deployment was skipped. Moved capability into tags.
Both are fixed and locked by tests in `tests/test_security.py`.
