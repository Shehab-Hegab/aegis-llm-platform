"""VRAM / KV-cache capacity estimator with explicit formulas and assumptions.

This is a theoretical planning tool, not a guarantee of runtime behaviour.
Architecture-specific overhead, fragmentation and CUDA context size always
affect real usage; the output states this in every report.
"""

from __future__ import annotations

from dataclasses import dataclass

BYTES_PER_PARAM = {"fp16": 2.0, "bf16": 2.0, "fp8": 1.0, "int8": 1.0, "int4": 0.5}


@dataclass(frozen=True)
class GpuEstimate:
    weights_gb: float
    kv_cache_gb: float
    kv_per_token_bytes: int
    overhead_gb: float
    runtime_reserve_gb: float
    total_gb: float
    gpu_vram_gb: float
    fits: bool
    headroom_gb: float
    assumptions: list[str]
    warnings: list[str]

    def to_dict(self) -> dict[str, object]:
        return {
            "weights_gb": round(self.weights_gb, 3),
            "kv_cache_gb": round(self.kv_cache_gb, 3),
            "kv_per_token_bytes": self.kv_per_token_bytes,
            "overhead_gb": round(self.overhead_gb, 3),
            "runtime_reserve_gb": self.runtime_reserve_gb,
            "total_gb": round(self.total_gb, 3),
            "gpu_vram_gb": self.gpu_vram_gb,
            "fits": self.fits,
            "headroom_gb": round(self.headroom_gb, 3),
            "assumptions": self.assumptions,
            "warnings": self.warnings,
        }


def estimate_vram(
    *,
    params_billions: float,
    precision: str = "fp16",
    context_length: int = 2048,
    concurrency: int = 1,
    layers: int = 32,
    kv_heads: int = 8,
    head_dim: int = 128,
    gpu_vram_gb: float = 4.0,
    overhead_factor: float = 1.15,
    runtime_reserve_gb: float = 0.5,
) -> GpuEstimate:
    if params_billions <= 0 or context_length <= 0 or concurrency <= 0:
        raise ValueError("params_billions, context_length and concurrency must be positive")
    if precision not in BYTES_PER_PARAM:
        raise ValueError(f"unsupported precision: {precision}")
    bytes_per_param = BYTES_PER_PARAM[precision]
    bytes_per_element = min(bytes_per_param, 2.0)

    weights_bytes = params_billions * 1e9 * bytes_per_param
    # K and V caches, one entry per layer per KV head per token.
    kv_per_token_bytes = 2 * layers * kv_heads * head_dim * bytes_per_element
    kv_bytes = kv_per_token_bytes * context_length * concurrency
    weights_gb = weights_bytes / 1024**3
    kv_gb = kv_bytes / 1024**3
    overhead_gb = (weights_gb + kv_gb) * (overhead_factor - 1.0)
    total_gb = (weights_gb + kv_gb) * overhead_factor + runtime_reserve_gb
    headroom = gpu_vram_gb - total_gb
    warnings: list[str] = []
    if not headroom >= 0:
        warnings.append(
            "Estimate exceeds available VRAM. Reduce precision, context length or concurrency, "
            "or use tensor parallelism / a larger GPU."
        )
    if precision == "int4":
        warnings.append(
            "int4 assumes a quantisation scheme that vLLM must explicitly support for this model; "
            "verify kernel and licence before planning a deployment."
        )
    warnings.append(
        "Theoretical estimate only: CUDA context, runtime fragmentation, activation buffers and "
        "architecture-specific overhead are not modelled exactly."
    )
    return GpuEstimate(
        weights_gb=weights_gb,
        kv_cache_gb=kv_gb,
        kv_per_token_bytes=int(kv_per_token_bytes),
        overhead_gb=overhead_gb,
        runtime_reserve_gb=runtime_reserve_gb,
        total_gb=total_gb,
        gpu_vram_gb=gpu_vram_gb,
        fits=headroom >= 0,
        headroom_gb=headroom,
        assumptions=[
            f"precision={precision} -> {bytes_per_param} bytes/parameter",
            f"KV cache: 2 (K+V) x {layers} layers x {kv_heads} KV heads x {head_dim} head_dim "
            f"x {bytes_per_element} bytes/element",
            f"context={context_length} tokens, concurrency={concurrency} sequences",
            f"architecture overhead factor={overhead_factor}, runtime reserve={runtime_reserve_gb} GB",
        ],
        warnings=warnings,
    )


def compare_precision(params_billions: float, **kwargs: object) -> list[dict[str, object]]:
    rows = []
    for precision in ("fp16", "fp8", "int8", "int4"):
        estimate = estimate_vram(params_billions=params_billions, precision=precision, **kwargs)  # type: ignore[arg-type]
        row = estimate.to_dict()
        row["precision"] = precision
        rows.append(row)
    return rows