# Monitoring

Prometheus scrapes `aegis-api:8000/metrics` every 15 s. Grafana provisioning
loads `Aegis — Platform Overview` automatically from
`monitoring/grafana/dashboards/platform-overview.json`.

## Metric catalogue

| Metric | Type | Labels |
| --- | --- | --- |
| `aegis_requests_total` | counter | model_id, environment, outcome |
| `aegis_request_duration_seconds` | histogram | model_id, environment |
| `aegis_policy_decisions_total` | counter | reason_code, outcome |
| `aegis_provider_errors_total` | counter | model_id, reason |
| `aegis_fallbacks_total` / `aegis_unsafe_fallback_total` | counter | from_model,to_model / from,to |
| `aegis_retries_total`, `aegis_circuit_breaker_opens_total` | counter | model_id |
| `aegis_http_429_total`, `aegis_timeout_total` | counter | model_id |
| `aegis_tokens_total` | counter | model_id, kind |
| `aegis_estimated_cost_usd_total` | counter | tenant, model_id |
| `aegis_rate_limit_rejections_total` | counter | tenant |
| `aegis_failure_injections_total` | counter | mode |
| `aegis_queue_depth`, `aegis_circuit_breaker_state` | gauge | model_id |

Low-cardinality rule: no prompts, user IDs or request IDs in labels. Cost
series use illustrative catalogue rates, not provider bills.

## Dashboards and alerts

Dashboard panels: request totals, policy denials, fallbacks, estimated cost,
duration p95, distribution by model, tokens by model, provider errors by reason.
Alerts: high error rate, high p95 latency, repeated fallback, policy rejection
anomaly, budget threshold.

## Verification status

- API `/metrics` and sample values are verified by `tests/test_api.py`.
- Prometheus/Grafana **rendering** requires Docker; not executed locally (see
  `docs/environment_assessment.md`). Screenshots are captured only if the stack
  actually runs; otherwise `docs/evidence_index.md` marks them pending.