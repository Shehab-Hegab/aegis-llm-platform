"""Deterministic local provider — no network, no GPU, no real credentials.

Failure injection is explicit and reversible, which makes reliability tests
reproducible in CI and in the live Reliability Lab.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass
from typing import Any

from ..domain import CompletionRequest, ModelRecord
from .base import Provider, ProviderError, ProviderResponse, estimate_tokens


@dataclass
class MockFailure:
    mode: str = "none"  # none | timeout | rate_limit | error | capacity
    calls_remaining: int = 0  # 0 means indefinite until cleared
    extra_latency_ms: float = 0.0


class MockProvider(Provider):
    name = "mock"

    def __init__(self, *, sleep: bool = False) -> None:
        self._failures: dict[str, MockFailure] = {}
        self.sleep = sleep

    def configure(
        self,
        model_id: str,
        mode: str = "none",
        calls: int = 0,
        extra_latency_ms: float = 0.0,
    ) -> None:
        valid = {"none", "timeout", "rate_limit", "error", "capacity"}
        if mode not in valid:
            raise ValueError(f"invalid failure mode: {mode}")
        if calls < 0 or extra_latency_ms < 0:
            raise ValueError("calls and extra_latency_ms must be non-negative")
        self._failures[model_id] = MockFailure(mode, calls, extra_latency_ms)

    def clear(self, model_id: str | None = None) -> None:
        if model_id:
            self._failures.pop(model_id, None)
        else:
            self._failures.clear()

    def state(self) -> dict[str, dict[str, object]]:
        return {
            mid: {
                "mode": f.mode,
                "calls_remaining": f.calls_remaining,
                "extra_latency_ms": f.extra_latency_ms,
            }
            for mid, f in self._failures.items()
        }

    def health(self) -> dict[str, Any]:
        active = self.state()
        return {
            "provider": self.name,
            "status": "DEGRADED" if active else "UP",
            "injected_failures": active,
            "note": "Deterministic local simulation; no network or GPU.",
        }

    def complete(self, request: CompletionRequest, model: ModelRecord) -> ProviderResponse:
        failure = self._failures.get(model.model_id)
        mode = failure.mode if failure else "none"
        if failure and mode != "none":
            if failure.calls_remaining > 0:
                failure.calls_remaining -= 1
            else:
                # Injection budget exhausted: this call and later calls recover.
                failure.mode = "none"
                mode = "none"
            if mode == "timeout":
                raise ProviderError("PROVIDER_TIMEOUT", "Simulated provider timeout", True)
            if mode == "rate_limit":
                raise ProviderError("PROVIDER_RATE_LIMIT", "Simulated HTTP 429", True)
            if mode == "capacity":
                raise ProviderError("CAPACITY_EXHAUSTED", "Simulated GPU capacity exhaustion", True)
            if mode != "none":
                raise ProviderError("PROVIDER_ERROR", "Simulated HTTP 500", True)

        started = time.perf_counter()
        latency_ms = model.base_latency_ms + (failure.extra_latency_ms if failure else 0.0)
        if self.sleep and latency_ms > 0:
            time.sleep(latency_ms / 1000.0)
        elapsed = (time.perf_counter() - started) * 1000.0
        prompt = request.prompt_text
        digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:12]
        content = (
            f"[SIMULATED {model.model_id}] deterministic completion {digest} "
            f"for {request.requested_task} task ({len(prompt)} chars)."
        )
        input_tokens = estimate_tokens(prompt)
        output_tokens = estimate_tokens(content)
        return ProviderResponse(
            content=content,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=max(latency_ms, elapsed),
            ttft_ms=round(max(latency_ms, elapsed) * 0.35, 3),
            simulated=True,
            provider_name=f"mock:{model.deployment_environment.value}",
        )