"""GPU capacity formulas and honesty checks."""

from __future__ import annotations

import pytest

from aegis.gpu import compare_precision, estimate_vram


def test_weights_formula() -> None:
    e = estimate_vram(params_billions=1.0, precision="fp16", context_length=1, concurrency=1, gpu_vram_gb=16)
    assert abs(e.weights_gb - 1e9 * 2 / 1024**3) < 1e-6
    assert abs(e.kv_per_token_bytes - 2 * 32 * 8 * 128 * 2) < 1e-9


def test_quantization_halves_weights() -> None:
    fp16 = estimate_vram(params_billions=7.0, precision="fp16", gpu_vram_gb=80)
    int8 = estimate_vram(params_billions=7.0, precision="int8", gpu_vram_gb=80)
    assert abs(fp16.weights_gb / int8.weights_gb - 2.0) < 1e-9


def test_context_and_concurrency_scale_kv_cache() -> None:
    base = estimate_vram(params_billions=3.0, context_length=1024, concurrency=1, gpu_vram_gb=40)
    double = estimate_vram(params_billions=3.0, context_length=1024, concurrency=2, gpu_vram_gb=40)
    assert abs(double.kv_cache_gb / base.kv_cache_gb - 2.0) < 1e-9


def test_gtx_1650_realism() -> None:
    e = estimate_vram(params_billions=8.0, precision="fp16", context_length=8192, concurrency=4, gpu_vram_gb=4)
    assert e.fits is False
    assert any("exceeds available VRAM" in w for w in e.warnings)


def test_assumptions_and_warnings_present() -> None:
    e = estimate_vram(params_billions=1.0, precision="int4", gpu_vram_gb=80)
    assert len(e.assumptions) >= 4
    assert any("Theoretical estimate only" in w for w in e.warnings)
    assert any("int4 assumes" in w for w in e.warnings)


def test_invalid_inputs() -> None:
    with pytest.raises(ValueError):
        estimate_vram(params_billions=0)
    with pytest.raises(ValueError):
        estimate_vram(params_billions=1, precision="fp32")


def test_compare_precision_rows() -> None:
    rows = compare_precision(3.0, gpu_vram_gb=24)
    assert [r["precision"] for r in rows] == ["fp16", "fp8", "int8", "int4"]
    assert rows[0]["weights_gb"] > rows[-1]["weights_gb"]