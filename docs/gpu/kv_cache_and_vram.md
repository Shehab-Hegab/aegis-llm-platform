# KV cache and VRAM planning

Implemented estimator: `aegis/gpu.py` (also exposed as `GET /gpu/estimate`).

## Formulas and assumptions

```
weights_bytes = params_billions * 1e9 * bytes_per_param
bytes_per_param: fp16/bf16=2, fp8=1, int8=1, int4=0.5

kv_per_token_bytes = 2 * layers * kv_heads * head_dim * bytes_per_element
bytes_per_element = min(bytes_per_param, 2)
kv_bytes = kv_per_token_bytes * context_length * concurrency

total_gb = (weights_bytes + kv_bytes) / 1024^3 * overhead_factor + runtime_reserve_gb
```

Defaults: `overhead_factor=1.15`, `runtime_reserve_gb=0.5`. These are planning
assumptions, **not guarantees**. CUDA context, activation buffers, runtime
fragmentation and architecture-specific allocator behaviour are not modelled
exactly. The estimator emits a warning saying so in every report.

## Example scenarios (computed by the estimator, not measured)

| Scenario | Result |
| --- | --- |
| 8B fp16, 8k context, concurrency 4, 4 GB GPU | Does **not** fit — explains why the GTX 1650 cannot serve this |
| 3B int8, 4k context, concurrency 4, 8 GB GPU | Fits with limited headroom (see `GET /gpu/estimate`) |
| 7B fp16 vs int8 | int8 halves weight memory |

Run `python -c 'from aegis.gpu import compare_precision; print(compare_precision(7.0, gpu_vram_gb=24))'`
to regenerate the precision comparison. Results are theoretical; a real deployment
must be validated on target hardware with `vllm serve` and its `/metrics`.

## Real-server metrics to collect when a GPU is available

Reverse-engineered from vLLM upstream source (`docs/usage/metrics.md`):

- `vllm:iteration_tokens_total`
- `vllm:time_to_first_token_seconds`
- `vllm:inter_token_latency_seconds`
- `vllm:request_prompt_tokens`, `vllm:request_generation_tokens`
- `vllm:request_queue_time_seconds`, `vllm:request_prefill_time_seconds`
- `vllm:request_decode_time_seconds`

These names are documented in `docs/research/upstream_recon.md` and can be added
to a Grafana GPU panel when real inference is enabled. They are **not** claimed
as measured in this repository.