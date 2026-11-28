# ADR-004: YAML seed + JSON snapshot for the Model Garden

- **Status:** Accepted
- **Context:** A database would add infrastructure weight to the default profile.
- **Decision:** Version-controlled YAML seed catalog plus a persisted JSON
  snapshot for admin mutations, behind a `ModelRegistry` interface.
- **Consequences:** Easy review of approved models in Git; single-writer local
  persistence. A production deployment can implement the same interface with
  PostgreSQL without changing policy/routing code.
- **Evidence:** `aegis/registry.py`, `tests/test_registry.py`.