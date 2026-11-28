# ADR-001: Evaluate policy before any gateway call

- **Status:** Accepted
- **Context:** LiteLLM supports fallbacks and routing, but its built-in fallback
  behaviour alone cannot enforce data residency across hybrid deployments.
- **Decision:** Implement an independent policy engine that produces the eligible
  candidate set. LiteLLM config is generated from the registry but is an
  execution detail only. Fallback candidates are re-evaluated by Aegis.
- **Consequences:** Slightly more code and an extra evaluation step; strong
  guarantee that a restricted request cannot reach an external provider.
- **Evidence:** `tests/test_policy.py`, `tests/test_resilience.py`,
  generated config header in `aegis/gateway_config.py`.