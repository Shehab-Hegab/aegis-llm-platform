# Threat model (lab exercise)

| Threat | Control | Test evidence |
| --- | --- | --- |
| Data exfiltration via external routing | Classification→environment allowlist; hybrid cloud adapters approved=false by default | `test_confidential_never_reaches_regional_or_hyperscaler` |
| Tenant data leakage | Tenant registry, class/region/model allowlists tenant-scoped | `test_tenant_model_allowlist_enforced`, `test_restricted_denied_for_unauthorised_tenant` |
| Prompt logging leakage | Fingerprint-only audit, forbidden-key filter, bounded metric labels | `test_audit_never_persists_raw_prompt`, `test_raw_prompt_absent_after_live_request` |
| Credential compromise | Keys via env/Secret templates; generated config uses `os.environ/` refs only | `test_generated_litellm_config_has_no_credentials` |
| Provider impersonation | Endpoint base URLs explicit; TLS-ready ingress; no default cloud credentials | adapter disabled-by-default tests |
| Gateway abuse | API key auth, RBAC, 1 MB body limit, 120 rpm sliding window | `test_models_require_key`, `test_rbac_admin_only` |
| Denial of service | Bounded retries, timeouts, circuit breakers, capacity-aware routing | `test_circuit_breaker_states`, `test_retry_uses_exponential_backoff_and_bounded_attempts` |
| Unsafe fallback | Re-run policy + trust guard + fail closed | `test_no_safe_fallback_fails_closed`, `test_confidential_request_never_falls_back_to_regional` |
| Model registry tampering | Admin-only mutations, patch field allowlist, persisted snapshot, audit events | `test_patch_health_and_validation`, `test_rbac_admin_only` |

## Residual risks

- The built-in demo API keys are public; replace them before any non-lab use.
- Cost values are illustrative, so cost controls are demonstrations, not billing.
- No TLS terminates locally; Kubernetes Ingress provides a TLS pattern only.
- Kubernetes and Terraform manifests were not executed (no cluster/CLI locally).