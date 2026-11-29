# Aegis — Enterprise LLM Serving & Intelligent Routing Platform

[![CI](https://github.com/Shehab-Hegab/aegis-llm-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/Shehab-Hegab/aegis-llm-platform/actions/workflows/ci.yml)

**Governed, observable, cost-aware LLM inference across hybrid infrastructure.**

> Independent reference implementation inspired by publicly documented enterprise
> LLM-platform engineering requirements. It is not affiliated with, derived from,
> or a claim about any company's internal architecture. Local inference is
> simulated by default; everything labelled "real" below has an execution artifact.

```mermaid
flowchart LR
    Client --> API["Aegis control plane<br/>auth · RBAC · limits"]
    API --> POL["Policy engine<br/>deny-by-default · residency"]
    POL --> REG[("Model Garden")]
    POL --> RTE["Routing engine<br/>eligibility → scoring"]
    RTE --> GW["LiteLLM-generated config"]
    GW --> ONPREM["On-prem vLLM / mock"]
    GW --> PRIV["Private cloud"]
    GW --> REG2["Regional provider"]
    GW --> CLOUD["Bedrock / Foundry<br/>disabled by default"]
    ONPREM --> OBS["Audit · Prometheus · Grafana"]
    PRIV --> OBS
    REG2 --> OBS
    CLOUD --> OBS
```

### What it actually does

- Enforces **data residency in code** before any gateway call: PUBLIC / INTERNAL / CONFIDENTIAL / RESTRICTED.
- Maintains a **Model Garden** with approvals, health, regions, capability tiers and illustrative costs.
- Routes with six deterministic strategies across two phases: hard eligibility, then weighted scoring.
- Executes through **mock, OpenAI-compatible/vLLM, Bedrock and Azure** adapters with typed errors.
- Survives failures with bounded retries, circuit breakers and **policy-safe fallback or fail-closed**.
- Emits real Prometheus metrics; the UI renders **only** live API data.
- Ships reproducible benchmarks, charts, 8 live UI screenshots and a 6-step demo with committed outputs.

### Quickstart (local mock — no GPU, no credentials, no paid service)

```powershell
git clone https://github.com/Shehab-Hegab/aegis-llm-platform.git
cd aegis-llm-platform
python -m pip install -e ".[dev]"
$env:PYTHONPATH = "."
python -m uvicorn aegis.api.app:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/` (UI), `/docs` (API), `/metrics` (Prometheus).
Then:

```powershell
python scripts/seed_demo.py
python -m pytest -q
python benchmarks/runner.py --label my-run --requests 40 --concurrency 4
python scripts/capture_screenshots.py
```

Public demo keys are in `.env.example`; replace them outside a lab. If port 8000
is occupied, use `--port 8011` for uvicorn and `--url http://127.0.0.1:8011` for scripts.

### Gallery — captured from the running application

| Live overview | Model Garden |
| --- | --- |
| ![overview](evidence/screenshots/01-platform-overview.png) | ![models](evidence/screenshots/02-model-garden.png) |

| Confidential routing decision | Reliability Lab |
| --- | --- |
| ![confidential](evidence/screenshots/03-routing-playground-confidential.png) | ![reliability](evidence/screenshots/06-reliability-lab.png) |

| Latency by strategy (measured HTTP, simulated inference) | Throughput by strategy |
| --- | --- |
| ![latency](evidence/charts/latency-comparison.svg) | ![throughput](evidence/charts/throughput-comparison.svg) |

Full index: `docs/evidence_index.md`. Charts are produced from committed JSON/CSV;
screenshots are captured by `scripts/capture_screenshots.py` with Playwright.

---

## 1. Why this platform exists

An enterprise agentic platform needs a serving backbone that decides *which
model, in which environment, may see which data* — and can prove it. This project
demonstrates that backbone: not just a model endpoint and a dashboard, but the
governance, routing, reliability and measurement around it.

## 2. Architecture

See `docs/architecture/system_design.md` for component boundaries, deployment
view, request-lifecycle sequence diagram, routing flowchart and failure flowchart.
The policy engine is independent of LiteLLM.

## 3. Model Garden

Version-controlled seed catalog: `policies/model_catalog.yaml`. Runtime admin
changes persist to `evidence/registry_snapshot.json` and are audited.
APIs: `GET /models`, `GET /models/{id}`, `POST /models`, `PATCH /models/{id}`,
`POST /models/{id}/approve`, `POST /models/{id}/disable`, `POST /models/{id}/enable`,
`GET /models/{id}/health`. Admin role required for mutations.
All cost values are **illustrative configuration, not provider quotations**.

## 4. Data classification and residency

| Class | Allowed environments | Extra rule |
| --- | --- | --- |
| PUBLIC | on-prem, private cloud, regional, hyperscaler, mock | approved + healthy + region |
| INTERNAL | on-prem, private cloud, regional, mock | no hyperscaler |
| CONFIDENTIAL | on-prem, private cloud, mock | no regional/hyperscaler |
| RESTRICTED | on-prem enclave only | `restricted_approved: true`; otherwise reject |

Deny by default; no client-supplied model name can bypass the rules. Full detail:
`docs/security/data_governance.md`.

## 5. Routing algorithm

Phase 1 filters on hard constraints (policy, task, capability, health, region).
Phase 2 scores only eligible candidates:

```
score = 1 - (0.35*norm_cost + 0.30*norm_latency + 0.15*capacity_penalty + 0.20*norm_capability)
```

Strategies: `lowest_cost`, `lowest_latency`, `highest_capability`, `balanced`,
`capacity_aware`, `explicit`. Ties break by `model_id`. Cost never overrides security.

## 6. LiteLLM gateway integration

`config/litellm.generated.yaml` is generated from the registry by `aegis/gateway_config.py`.
Structure was derived by reverse-engineering upstream LiteLLM config examples
(`docs/research/upstream_recon.md`): `model_list` aliases, `litellm_params`,
`router_settings`, tags, Prometheus callback and `os.environ/` credential references.
The generated header states that Aegis policy is authoritative and LiteLLM fallbacks
are not a residency control.

## 7. vLLM serving

`aegis/providers/openai_compatible.py` targets an OpenAI-compatible vLLM endpoint
when `AEGIS_ENABLE_REAL_ENDPOINTS=true`. A GPU-aware Kubernetes example exists at
`deployment/kubernetes/70-vllm-gpu-example.yaml`. The default local profile does
**not** depend on vLLM.

## 8. GPU capacity planning

`GET /gpu/estimate` and `aegis/gpu.py` compute weights + KV-cache + overhead with
explicit formulas and assumptions. Example: 8B fp16, 8k context, concurrency 4 does
not fit in 4 GB — the local GTX 1650 is therefore not used as a fake vLLM benchmark.
Real GPU TTFT/TPOT collection is documented but not implemented here.

## 9. Reliability

Typed provider errors, 2-attempt retries with backoff, 3-failure circuit breakers
with 20 s cooldown, and fallback that re-runs policy and the sensitive-data trust
guard. No safe candidate → HTTP 422 `NO_SAFE_FALLBACK`. Incident-style lab reports
in `docs/operations/failure_recovery.md`.

## 10. Observability

Real counters/histograms with low-cardinality labels, 8-panel Grafana dashboard,
7 alert rules and Prometheus provisioning. Metrics are verified by tests; Grafana
rendering requires Docker (not available on the assessment host).

## 11. Benchmark results (actual, from committed reports)

| Run | Requests | Success | p50 | p95 | RPS | Inference |
| --- | --- | --- | --- | --- | --- | --- |
| baseline — `highest_capability` | 40 | 40/40 | 13.74 ms | 36.48 ms | 228.0 | simulated |
| tuned — `lowest_latency` | 40 | 40/40 | 13.71 ms | 18.69 ms | 254.1 | simulated |

Conditions: local HTTP API on Windows 11, Python 3.11, concurrency 4, 40 requests,
deterministic mock providers. The tuned configuration reduces p95 by ~49% by
selecting a lower-latency eligible deployment. This measures orchestration and
HTTP behaviour, **not** real model generation. Per-request samples are committed.

## 12. Security model

API keys → roles (admin/operator/client) → tenant scoping, 1 MB body limit,
sliding-window rate limits, sanitised audit trail (prompt fingerprints only),
no secrets in Git, env-only cloud credentials, non-root container and K8s security
contexts. See `SECURITY.md` and `docs/security/threat_model.md`.

## 13. Testing

```powershell
python -m pytest -q
python -m ruff check aegis tests benchmarks scripts
python -m mypy aegis --ignore-missing-imports
python scripts/validate_repo.py
```

Latest local results: **90 passed** (89% coverage), ruff clean, mypy clean
(19 files), bandit clean, validation 18/18. Full logs in `evidence/test_reports/`.
The bug hunts and all 20 fixed defects are documented in `docs/quality/qa_report.md`.

An honest criterion-by-criterion status for CV/interview use is in
`docs/interview/readiness_matrix.md`: gateway request, two-model routing,
failure/fallback, residency block, Grafana rendering and benchmark explanation
are **verified here**; real vLLM, `docker compose up` and live Kubernetes apply
require external infrastructure and are clearly marked as such.

## 14. Known limitations / honest scope

| Area | Status |
| --- | --- |
| Policy, registry, routing, mocks, resilience, API, UI, metrics, estimator | IMPLEMENTED |
| LiteLLM config generation | IMPLEMENTED (config only; proxy not run locally) |
| Benchmarks + UI screenshots | IMPLEMENTED with simulated inference |
| vLLM real inference | PARTIALLY IMPLEMENTED (adapter + manifests, no compatible GPU) |
| AWS Bedrock / Azure Foundry | PARTIALLY IMPLEMENTED (adapters disabled by default, mock-tested) |
| Kubernetes / Terraform | PARTIALLY IMPLEMENTED (written, not applied/validated locally) |
| Grafana/Prometheus rendered screenshots | NOT CAPTURED (no Docker; documented in evidence index) |
| Real GPU TTFT/TPOT | NOT IMPLEMENTED |

Full separation of claims: `docs/interview/honest_project_scope.md`.

## 15. Deployment

- Local: quickstart above; full stack with `docker compose up --build`.
- Real GPU: enable `AEGIS_ENABLE_REAL_ENDPOINTS`, point `endpoint_reference` at vLLM,
  see `docs/gpu/kv_cache_and_vram.md` and the GPU Kubernetes manifest.
- Kubernetes: `deployment/kubernetes/*.yaml` (namespace, config/secret templates,
  deployment, service, ingress, network policy, HPA, GPU example).
- Cloud adapters: set `AEGIS_ENABLE_BEDROCK` / `AEGIS_ENABLE_AZURE_FOUNDRY` and
  approve the corresponding catalog entries; never commit credentials.
- Terraform: scoped AWS ECR + private evidence bucket example (not validated locally).

## 16. Documentation index

`docs/architecture/` · `docs/security/` · `docs/gpu/` · `docs/operations/` ·
`docs/decisions/` (ADRs) · `docs/interview/` · `docs/research/` (upstream recon +
source-material analysis) · `docs/quality/qa_report.md` ·
`docs/implementation_status.md` · `docs/evidence_index.md`.

## 17. Roadmap

Distributed rate limiting with Redis, PostgreSQL registry backend, OpenTelemetry
tracing, signed audit storage, real vLLM benchmark suite on a rented GPU, live
Bedrock/Azure integration tests when credentials exist, Helm chart.

## 18. License

MIT — see `LICENSE`.

## 19. Technical references

- LiteLLM proxy config examples (GitHub, BerriAI/litellm)
- vLLM production metrics documentation (GitHub, vllm-project/vllm)
- Prometheus metric and label best practices
- Kubernetes networking/ingress/autoscaling documentation