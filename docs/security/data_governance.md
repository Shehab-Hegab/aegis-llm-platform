# Data governance

## Classification matrix (demonstration policy, version 1.2.0)

| Class | Allowed environments | Extra rule |
| --- | --- | --- |
| PUBLIC | On-prem, private cloud, regional, hyperscaler, mock | Approved + healthy + region |
| INTERNAL | On-prem, private cloud, regional, mock | Hyperscaler routes forbidden |
| CONFIDENTIAL | On-prem, private cloud, mock | Regional/hyperscaler routes forbidden |
| RESTRICTED | On-prem enclave only | `restricted_approved: true`, tenant must be authorised; otherwise reject |

This is an engineering demonstration, not legal advice. Policies live in
`policies/data_classification.yaml`, `policies/tenants.yaml` and
`policies/model_catalog.yaml` and are editable without code changes.

## Enforcement points

1. Policy evaluation before routing — the client cannot name a model or
   environment to bypass rules.
2. Fallback re-evaluation — every fallback candidate must be in the original
   eligible set, pass the sensitive-data trust guard, and be marked
   `fallback_eligible`.
3. LiteLLM config contains only environment-variable references and no
   credentials; the generated header records that LiteLLM fallbacks are not a
   data-residency control.
4. Cloud adapters are disabled by default (`AEGIS_ENABLE_BEDROCK`,
   `AEGIS_ENABLE_AZURE_FOUNDRY`, `AEGIS_ENABLE_REAL_ENDPOINTS`).
5. Audit events store prompt fingerprints, not text. Metric labels never include
   prompts, user IDs or request IDs.

## API note

`POST /policy/evaluate` accepts a `tenant_id` field for form compatibility, but
it is **ignored**. The tenant always comes from the authenticated `X-API-Key`;
a caller cannot switch tenants by editing the request body. This is covered by
`test_body_tenant_cannot_override_api_key_tenant`.

## Reason codes

`INVALID_CLASSIFICATION`, `UNKNOWN_TENANT`, `TENANT_CLASS_DENIED`,
`REGION_DENIED`, `MODEL_NOT_FOUND`, `MODEL_NOT_APPROVED`, `MODEL_DISABLED`,
`MODEL_UNHEALTHY`, `CLASSIFICATION_NOT_ALLOWED`, `ENVIRONMENT_NOT_ALLOWED`,
`REGION_NOT_ALLOWED`, `TASK_NOT_SUPPORTED`, `CAPABILITY_INSUFFICIENT`,
`TENANT_MODEL_DENIED`, `RESTRICTED_NOT_APPROVED`, `NO_ELIGIBLE_MODEL`,
`UNSAFE_FALLBACK`, `NO_SAFE_FALLBACK`, `POLICY_DENIED`.

## Verified tests

`tests/test_policy.py` (classification, tenant, region, explicit model,
restricted enclave, capability, task), `tests/test_resilience.py` (unsafe
fallback blocked, fail closed), `tests/test_api.py` (restricted request blocked
end-to-end), `tests/test_security.py` (no raw prompt in logs or generated config).