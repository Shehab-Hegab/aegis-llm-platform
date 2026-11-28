# System design

## Component boundaries

| Component | Responsibility | Independently testable |
| --- | --- | --- |
| `aegis.domain` | Shared types and trust ranking | yes (implicitly) |
| `aegis.registry` | Model Garden: seed catalog, approval, health, persistence | yes |
| `aegis.policy` | Classification, residency, tenant and task evaluation | yes |
| `aegis.routing` | Eligibility-filtered scoring and strategy selection | yes |
| `aegis.providers` | Mock, vLLM/OpenAI-compatible, Bedrock, Azure adapters | yes |
| `aegis.resilience` | Retries, circuit breakers, safe fallback, fail-closed | yes |
| `aegis.api` | REST control plane, RBAC, rate limits, UI, `/metrics` | yes |
| `aegis.gateway_config` | LiteLLM config generated from the registry | yes |
| `aegis.gpu` | Theoretical VRAM / KV-cache estimator | yes |
| `aegis.audit` | Sanitised JSONL audit trail | yes |

The policy engine is deliberately separate from the LiteLLM integration. The
gateway is an execution layer; it never decides whether data may leave a trust
boundary.

## Logical architecture

```mermaid
flowchart TD
    C[Client / Agent Application] --> G[FastAPI Control Plane<br/>auth · RBAC · rate limit]
    G --> P[Policy Engine<br/>classification · residency · tenant]
    P --> R[Model Garden<br/>approved registry]
    P --> RE[Routing Engine<br/>eligibility → scoring]
    RE --> L[LiteLLM-compatible config<br/>aliases · retries · Prometheus callback]
    L --> O[On-prem vLLM / mock]
    L --> PR[Private cloud endpoint]
    L --> RG[Regional provider]
    L --> CL[AWS Bedrock / Azure Foundry<br/>disabled by default]
    O --> A[Audit + Prometheus + Grafana]
    PR --> A
    RG --> A
    CL --> A
```

## Deployment view

```mermaid
flowchart LR
    subgraph Local["Local mock profile (default)"]
      API[uvicorn :8000] --> PROM[Prometheus :9090]
      API --> GRAF[Grafana :3000]
      API --> UI[Control-plane UI]
    end
    subgraph Optional["Optional profiles"]
      LITE[LiteLLM :4000]
      VLLM[vLLM on GPU host :9000]
      K8S[Kubernetes namespace aegis]
    end
    API -. gateway profile .-> LITE
    LITE -. real endpoint enabled .-> VLLM
    API -. manifests .-> K8S
```

## Request lifecycle

```mermaid
sequenceDiagram
    participant Client
    participant API as Control plane
    participant Policy
    participant Router
    participant Dispatcher
    participant Provider
    Client->>API: POST /v1/chat/completions (classification, task, strategy)
    API->>Policy: evaluate_request(tenant, class, region, task, capability)
    Policy-->>API: allowed + eligible models + reason codes
    alt denied
        API-->>Client: 422 fail_closed + reason_code
    else allowed
        API->>Router: route(eligible, strategy)
        Router-->>API: ranked candidates + explanation
        API->>Dispatcher: dispatch(request, policy, routing)
        loop attempts and policy-safe fallbacks
            Dispatcher->>Provider: complete (retry/backoff, circuit breaker)
            Provider-->>Dispatcher: response or typed error
        end
        Dispatcher-->>API: response or NO_SAFE_FALLBACK
        API->>API: audit (fingerprint only) + metrics
        API-->>Client: OpenAI-shaped response + aegis decision object
    end
```

## Design choices

1. **One API service, clear internal modules** instead of twenty microservices.
   Boundaries are enforced by module interfaces and tests, not network hops.
2. **Policy before routing before execution.** Cost/latency never evaluate a
   candidate that policy rejected.
3. **JSON snapshot persistence** for the Model Garden instead of a mandatory
   PostgreSQL dependency; swap in a DB behind the same interface for production.
4. **Fail closed.** Unsafe fallback is recorded as a metric and never executed.
5. **Evidence over claims.** Every documented metric comes from a script in
   `benchmarks/` or `scripts/` and has a committed output under `evidence/`.