# Likely technical questions and precise answers

**Q: Why not rely on LiteLLM fallbacks for residency?**
A: LiteLLM fallbacks optimise availability, not data policy. Aegis evaluates
policy first and re-checks every fallback candidate; a restricted request can
never reach a lower-trust environment. See ADR-001 and the unsafe-fallback test.

**Q: How is routing deterministic?**
A: Eligibility is a fixed rules evaluation; scoring uses normalised values over
the eligible set and ties break by `model_id`. No randomness in decisions.
Timestamps are the only non-deterministic field and are excluded from decision
comparison tests.

**Q: What does the VRAM estimator assume?**
A: Weights = params × bytes/param; KV = 2 × layers × kv_heads × head_dim ×
bytes/element × context × concurrency; plus a 1.15 overhead factor and a 0.5 GB
reserve. It prints assumptions and warns that runtime fragmentation is not
modelled. It is planning guidance, not a deployment guarantee.

**Q: Did you run real vLLM?**
A: No compatible GPU was available (GTX 1650, ~4 GB). The vLLM/OpenAI-compatible
adapter, serving manifest and metric names are documented; real inference tests
are explicitly listed as not implemented. This is stated in the README matrix.

**Q: How do you prevent prompt leakage in logs?**
A: Audit stores a SHA-256 prefix and length only; a forbidden-key filter drops
prompt/message/api_key fields; metric labels never include prompts or IDs. Tests
send a unique marker and verify it never appears in the audit file.

**Q: Why a JSON snapshot instead of PostgreSQL?**
A: To keep the default profile dependency-free while preserving admin mutations.
The registry interface allows a DB-backed implementation without touching
policy/routing code (ADR-004).

**Q: What were the benchmark conditions?**
A: 40 requests, concurrency 4, against the local API over HTTP, deterministic
mock providers. P50/P95/RPS are real measurements of the orchestration path;
token generation was simulated. Reports include system metadata and limitations.

**Q: How would you productionise this?**
A: Add PostgreSQL for the registry, Redis for distributed rate limits, real
LiteLLM proxy with policy-aware callbacks, GPU node pool for vLLM with DCGM
metrics, OTel tracing, signed audit storage, and a proper secrets manager.