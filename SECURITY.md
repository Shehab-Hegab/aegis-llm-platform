# Security policy

## Reporting
Please report vulnerabilities privately via GitHub Security Advisories. Do not
open a public issue containing exploit details.

## Scope and caveats
This is an independent reference implementation for a portfolio/demo. The
built-in API keys are public demo credentials and must be replaced via
`AEGIS_API_KEYS` before the system is exposed beyond a local lab. The local
profile uses simulated providers only; treat all cost figures as illustrative.

## Controls implemented
- Deny-by-default policy evaluation with explicit allowlists and versioning.
- Tenant isolation and RBAC (admin / operator / client roles).
- No raw prompts in audit logs or metrics labels; prompts are fingerprinted.
- Request size limits, rate limiting, bounded retries and circuit breakers.
- Fail-closed fallback that re-checks policy and environment trust rank.
- Generated LiteLLM config contains environment-variable references only.
- Adapters for vLLM, AWS Bedrock and Azure AI Foundry are disabled by default.