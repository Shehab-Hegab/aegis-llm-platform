# Honest project scope

Independent reference implementation inspired by publicly documented enterprise
LLM platform requirements. It is **not** built from any company's private
architecture, source code, infrastructure, customer data or internal incidents.

| Area | Status | What exists / what does not |
| --- | --- | --- |
| Policy engine + residency | IMPLEMENTED | Versioned rules, deny-by-default, tests, live API |
| Model Garden | IMPLEMENTED | YAML seed, JSON persistence, approval/health APIs |
| Routing engine | IMPLEMENTED | 2-phase, 6 strategies, deterministic tests |
| Mock providers + reliability | IMPLEMENTED | Typed errors, retries, circuit breaker, safe fallback |
| Prometheus instrumentation | IMPLEMENTED | Real counters/histograms verified by tests |
| Control-plane UI | IMPLEMENTED | Real API data only, no hardcoded metrics |
| LiteLLM config generation | IMPLEMENTED (config) | Generated from registry; no live LiteLLM proxy run locally |
| Benchmark runner | IMPLEMENTED (simulated inference) | Real HTTP measurements; mock token generation |
| vLLM real serving | PARTIALLY IMPLEMENTED | Adapter + manifests + docs; no compatible GPU here |
| AWS Bedrock / Azure Foundry | PARTIALLY IMPLEMENTED | Adapters with lazy SDK imports, disabled by default; no live credentials |
| Kubernetes | PARTIALLY IMPLEMENTED | Manifests written; not applied (no cluster/kubectl) |
| Terraform | PARTIALLY IMPLEMENTED | Scoped AWS example; not validated (no terraform) |
| Grafana rendering | PARTIALLY IMPLEMENTED | Provisioning files; not run locally (no Docker) |
| Real GPU benchmarks / TTFT / TPOT | NOT IMPLEMENTED | Honestly omitted, with formulas and collection plan documented |

## Interview Narrative

> "I studied publicly documented requirements for enterprise LLM serving
> platforms and built an independent reference implementation to demonstrate
> how I would approach them. The core is a policy engine that decides where a
> request may go before any gateway call, a routing engine that ranks only
> policy-approved deployments, and a dispatcher that fails closed when no safe
> fallback exists. I deliberately used simulated providers locally because my
> hardware cannot run a representative model, and documented exactly what would
> need a real GPU, cloud credentials or a Kubernetes cluster."