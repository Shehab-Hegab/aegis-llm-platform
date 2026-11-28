# Failure and recovery

## Mechanisms

- **Typed provider errors** — `PROVIDER_TIMEOUT`, `PROVIDER_RATE_LIMIT` (HTTP 429),
  `PROVIDER_ERROR` (5xx), `CAPACITY_EXHAUSTED`, `ADAPTER_DISABLED`.
- **Bounded retries** — 2 attempts by default in the API, exponential backoff
  with optional jitter; non-retryable configuration errors stop immediately.
- **Circuit breaker** — opens after 3 failures, 20 s cooldown, then HALF_OPEN.
- **Safe fallback** — ranked candidates are re-checked against policy; sensitive
  classes cannot downgrade environment trust; no candidate means fail closed.
- **Failure injection** — `POST /reliability/inject` (operator/admin) with
  bounded call counts and `POST /reliability/reset`.

## Failure/recovery flowchart

```mermaid
flowchart TD
    A[Dispatch to selected model] --> B{Circuit closed?}
    B -- no --> F[Mark CIRCUIT_OPEN; try next candidate]
    B -- yes --> C[Attempt with retries]
    C --> D{Success?}
    D -- yes --> E[Return response; reset breaker]
    D -- no --> G{Candidate eligible on re-check + trust guard?}
    G -- no --> H[UNSAFE_FALLBACK metric; skip]
    G -- yes --> I[Next ranked candidate]
    I --> J{Candidates left?}
    J -- yes --> B
    J -- no --> K[NO_SAFE_FALLBACK; HTTP 422; audit event]
    K --> L[Operator resets injection / provider recovers]
    L --> M[Breaker half-open → closed after success]
```

## Lab incident reports (controlled exercises, not real customer incidents)

### IR-01 — Primary model unavailable
Injected `error` on `onprem-llama31-8b`. Detection: typed `PROVIDER_ERROR` after
2 attempts. Impact: no data loss. Root cause: simulated provider fault.
Mitigation: fallback to `private-gpt4o-mini` (policy re-approved). Recovery:
injection budget exhausted / reset; breaker closes on next success. Evidence:
`evidence/demo_run.json`, metric `aegis_fallbacks_total`.

### IR-02 — Provider 429 / timeout
Injected `rate_limit` and `timeout` on mock models. Detection: `aegis_http_429_total`
and `aegis_timeout_total`. Mitigation: bounded retry then safe fallback. Evidence:
`tests/test_resilience.py`, Prometheus alert `RepeatedFallback`.

### IR-03 — GPU capacity exhaustion
Injected `capacity` mode. Detection: `CAPACITY_EXHAUSTED`. Mitigation:
capacity-aware routing selects an available candidate; if none, fail closed.

### IR-04 — Unauthorised residency route blocked
`RESTRICTED` request from `acme-retail`; detection `TENANT_CLASS_DENIED`.
Mitigation: 422 fail closed, no provider call. Evidence: `test_restricted_request_is_blocked`
and `evidence/demo_run.json`.