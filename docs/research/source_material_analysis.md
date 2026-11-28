# Analysis of the provided source material

The workspace contained one engineering brief (`New Text Document.txt`, Arabic)
and six JPEG reference images with opaque base64-style filenames. All were
inspected before implementation.

## Brief analysis

The brief targets the SDG Group "MLOps / Platform Engineer: LLM Serving & Model
Routing" role. Key published requirements mapped into this repository:

| Requirement from brief | Where addressed |
| --- | --- |
| Self-hosted vLLM on on-prem GPU | `aegis/providers/openai_compatible.py`, `deployment/kubernetes/70-vllm-gpu-example.yaml`, GPU docs |
| LiteLLM model gateway | `aegis/gateway_config.py`, `config/litellm.generated.yaml`, docker profile `gateway` |
| Model Garden registry | `aegis/registry.py`, `policies/model_catalog.yaml`, 7 registry APIs |
| Data residency | `aegis/policy.py`, classification/tenant YAML, unsafe-fallback tests |
| GPU sizing, KV-cache, quantization | `aegis/gpu.py`, GPU docs and estimator API |
| Multi-environment + Bedrock/Azure | providers + disabled-by-default adapters |
| Fallback, reliability, observability | `aegis/resilience.py`, metrics, Grafana dashboard, alerts |
| Kubernetes, CI/CD, Terraform | manifests, GitHub Actions workflow, scoped AWS example |
| Honest evidence | `evidence/`, `docs/implementation_status.md`, no fabricated metrics |

The brief explicitly warns against: fabricated numbers, using a GTX 1650 as a
real vLLM benchmark, building 20 pointless services, and claiming a company's
internal architecture. All four warnings were treated as hard constraints.

## Reference image analysis (what each proves / inspired)

| Image (copied to H:\Temp\opencode\sdg-review\image_0N.jpg) | Content | Design implication |
| --- | --- | --- |
| 01 | Grafana "Friendli Engine" overview: throughput 1.13 req/s, P90 latency 375 ms, P90 TTFT 12.6 ms, queue panels | Overview cards must show throughput, latency, TTFT and queue; our UI shows real API metrics and labels simulated TTFT as such |
| 02 | Grafana vLLM Metrics: iteration/generation tokens, prompt tokens, TTFT counter | Confirms the upstream metric contract; our GPU doc lists the exact `vllm:*` names and our mock emits equivalent token/TTFT application metrics |
| 03 | Routing Console: client → MetisRouter → primary/fallback/standby, request trace with policy matched, tokens and cost | Routing Playground shows policy decision, ranked candidates, selected model, environment, tokens and illustrative cost; no fabricated request IDs |
| 04 | Model Garden UI: filters by location/provider/context, columns for modality, price, capabilities, status | Our Model Garden table shows environment, approval, classes, regions, capability, illustrative cost, simulated badge |
| 05 | Weights & Biases evaluation comparison: radar and bar charts with real score deltas | Benchmark Center charts must derive from real run data; our charts read benchmark JSON only |
| 06 | Multi-agent pipeline: circuit breakers, retries, exponential backoff, dead letter queue | Reliability Lab with circuit breaker states, bounded retries, safe fallback, fail-closed error instead of a fake dead-letter queue |

These images are **target UI references**, not results from this project. No image
was reused as proof of functionality; screenshots, if any, are captured from the
running Aegis application only.