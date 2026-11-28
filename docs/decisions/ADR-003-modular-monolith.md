# ADR-003: Modular service boundaries instead of many microservices

- **Status:** Accepted
- **Context:** A twenty-container demo obscures which component enforces which
  guarantee and is hard to test on a laptop.
- **Decision:** One FastAPI control plane with separately testable modules
  (registry, policy, routing, providers, resilience, metrics, audit).
- **Consequences:** Simpler deployment; scale-out via replicas rather than
  service sprawl; interfaces can later be split into services if needed.
- **Evidence:** `docs/architecture/system_design.md`, 65 unit/integration tests.