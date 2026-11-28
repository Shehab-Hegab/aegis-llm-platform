# Request lifecycle

1. **Authentication.** `X-API-Key` is mapped to a role and tenant. Rate limiting
   uses a 60-second sliding window per key. Request bodies above 1 MB are
   rejected with HTTP 413 before parsing.
2. **Normalisation.** `prompt` and `messages` are unified into a
   `CompletionRequest`; the raw text is fingerprinted (SHA-256 prefix) and never
   written to logs or metric labels.
3. **Policy evaluation (Phase 1).** The engine checks tenant registration,
   tenant class authorisation, region authorisation, model approval, enablement,
   health, classification allowlist, environment allowlist, region allowlist,
   task support, capability floor, tenant model allowlist and residency tags.
   Deny by default. Output carries `policy_version`, timestamp, and rejected
   candidates with reason codes.
4. **Routing (Phase 2).** Only eligible model IDs are scored. Strategy selects
   the ordering; ties break by `model_id` for determinism. The winner and its
   explanation are attached to the response.
5. **Execution.** The dispatcher walks the ranked list. Each attempt goes
   through a per-model circuit breaker and a bounded retry policy. A fallback
   candidate is accepted only if it re-passes policy and the sensitive-data
   trust guard. Otherwise it is skipped and counted as `UNSAFE_FALLBACK`.
6. **Cost and audit.** Input/output tokens are estimated or returned by the
   provider; cost is computed from illustrative catalogue rates. A sanitised
   audit event is appended to `evidence/audit/decisions.jsonl`.
7. **Response.** OpenAI-shaped JSON plus an `aegis` object containing policy,
   routing, environment, simulated flag, latency, fallback chain and attempts.

## Observability during the lifecycle

Counters: requests (by outcome/model/environment), policy decisions (by reason),
provider errors, 429s, timeouts, retries, fallbacks, unsafe fallbacks, tokens,
estimated cost, rate-limit rejections, failure injections.
Histogram: request duration. Gauges: queue depth, circuit-breaker state.