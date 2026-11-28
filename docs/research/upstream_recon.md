# Upstream reverse-engineering recon

Purpose: study real production source to derive configuration semantics and
metric contracts, then implement an independent system with the useful patterns.
No upstream code was copied; findings were translated into our own interfaces.

## Method

```powershell
gh api "repos/BerriAI/litellm/git/trees/main?recursive=1" --jq '.tree[].path | select(test("config.yaml.example$|routing"))'
curl.exe -sL https://raw.githubusercontent.com/BerriAI/litellm/main/litellm/proxy/example_config_yaml/load_balancer.yaml
curl.exe -sL https://raw.githubusercontent.com/BerriAI/litellm/main/litellm/proxy/example_config_yaml/aliases_config.yaml
curl.exe -sL https://raw.githubusercontent.com/BerriAI/litellm/main/litellm/proxy/example_config_yaml/enterprise_config.yaml
curl.exe -sL https://raw.githubusercontent.com/vllm-project/vllm/main/docs/usage/metrics.md
```

Fetched snapshots are stored in `H:\Temp\opencode\sdg-review\` (outside the repo,
so no third-party source is committed). Reviewed on 2026-11-28.

## LiteLLM findings (from real config examples)

| Upstream construct | Observed semantics | Our implementation |
| --- | --- | --- |
| `model_list[].model_name` | Stable alias used by clients | `model_id` is the Aegis alias and registry key |
| `litellm_params.model` | Actual upstream target | `endpoint_reference` + provider field in registry |
| `tpm` / `rpm` per deployment | Provider capacity declaration | `maximum_concurrency` + `base_latency_ms` and capacity-aware routing |
| `router_settings.enable_tag_filtering` | Select deployments by tags | `tags: [environment, aegis-governed]` in generated config |
| `callbacks: ["prometheus"]` | Native Prometheus callback | Aegis emits its own `aegis_*` metrics; generated config retains the upstream callback |
| aliases example | Client-facing name can map to a different upstream | Registry alias pattern; explicit model requests still policy-filtered |
| env-var API keys (`os.environ/...`) | Credentials are references, not literals | `gateway_config.py` emits `os.environ/` references only |

Critical gap identified: upstream fallbacks are availability mechanisms. They do
not express our RESTRICTED/CONFIDENTIAL residency rules. Hence ADR-001: the
policy layer is authoritative and falls back only after re-evaluation.

## vLLM findings (from `docs/usage/metrics.md`)

Real metric names observed on the `/metrics` endpoint:

```
vllm:iteration_tokens_total          vllm:time_to_first_token_seconds
vllm:inter_token_latency_seconds     vllm:request_prompt_tokens
vllm:request_generation_tokens       vllm:request_queue_time_seconds
vllm:request_prefill_time_seconds    vllm:request_decode_time_seconds
vllm:request_max_num_generation_tokens
```

Our dashboard and GPU docs reference these names for a future real-GPU profile.
In the local profile we emit equivalent `aegis_*` application metrics; we never
claim to have scraped `vllm:*` series locally.

## Resulting design decisions

1. Generated LiteLLM config mirrors upstream structure so it is recognisable and
   usable, but contains no secrets and no residency claims.
2. Routing weights and strategies mirror the ideas of cost/latency/capacity
   routing while remaining independent and fully tested.
3. Metric naming follows Prometheus best practice and keeps cardinality bounded.