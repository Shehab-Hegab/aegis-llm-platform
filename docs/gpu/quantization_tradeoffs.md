# Quantization trade-offs

| Precision | Bytes/parameter | Expected benefit | Cost / caveat |
| --- | --- | --- | --- |
| fp16 / bf16 | 2 | Best numerical fidelity | Highest VRAM and memory bandwidth |
| fp8 | 1 | Roughly halves weights; good throughput on supported GPUs | Requires hardware/kernel support |
| int8 | 1 | Similar memory saving to fp8 | Accuracy drift on some tasks; calibration matters |
| int4 | 0.5 | Largest memory saving; enables larger concurrent batches | Kernel availability and licence must be verified per model |

The estimator in `aegis/gpu.py` shows the memory effect of each choice and
explicitly warns that int4 assumes a quantisation scheme vLLM must support for
the specific model.

**Status:** formulas implemented and unit-tested; real before/after inference
measurements are **not** present because no compatible GPU was available. Do not
interpret the illustrative comparison as a measured quality or latency result.
When a GPU is available, use `vllm serve ... --quantization <scheme>` with the
same workload and record TTFT, TPOT, tokens/s, error rate and VRAM utilisation.