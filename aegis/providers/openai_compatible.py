"""Real OpenAI-compatible provider (vLLM / private cloud / regional endpoints).

This adapter performs real HTTP inference when explicitly enabled and given a
base URL and key via environment variables. It is disabled by default so the
local quickstart needs no credentials or paid services.
"""

from __future__ import annotations

import os
import time
from typing import Any

import httpx

from ..domain import CompletionRequest, ModelRecord
from .base import AdapterDisabled, Provider, ProviderError, ProviderResponse


class OpenAICompatibleProvider(Provider):
    name = "openai-compatible"

    def __init__(self, *, timeout_s: float = 30.0, client: httpx.Client | None = None) -> None:
        self.timeout_s = timeout_s
        self._client = client

    def _base_url(self, model: ModelRecord) -> str:
        ref = model.endpoint_reference
        if ref.startswith("os.environ/"):
            return os.environ.get(ref.split("/", 1)[1], "")
        return ref

    def health(self) -> dict[str, Any]:
        enabled = os.environ.get("AEGIS_ENABLE_REAL_ENDPOINTS", "false").lower() == "true"
        return {
            "provider": self.name,
            "status": "CONFIGURED" if enabled else "DISABLED",
            "note": "Real endpoints are opt-in; local profile uses mocks.",
        }

    def complete(self, request: CompletionRequest, model: ModelRecord) -> ProviderResponse:
        if os.environ.get("AEGIS_ENABLE_REAL_ENDPOINTS", "false").lower() != "true":
            raise AdapterDisabled("OpenAI-compatible/vLLM endpoint")
        base_url = self._base_url(model)
        if not base_url:
            raise ProviderError(
                "INVALID_ENDPOINT_CONFIG", "No endpoint base URL configured for model", False
            )
        api_key = os.environ.get("AEGIS_REAL_ENDPOINT_API_KEY", "")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model.model_id,
            "messages": request.messages,
            "max_tokens": request.max_tokens,
        }
        started = time.perf_counter()
        try:
            with (self._client or httpx.Client(timeout=self.timeout_s)) as client:
                response = client.post(
                    f"{base_url.rstrip('/')}/chat/completions", json=payload, headers=headers
                )
        except httpx.TimeoutException as exc:
            raise ProviderError("PROVIDER_TIMEOUT", str(exc), True) from exc
        except httpx.HTTPError as exc:
            raise ProviderError("PROVIDER_ERROR", str(exc), True) from exc
        latency_ms = (time.perf_counter() - started) * 1000.0
        if response.status_code == 429:
            raise ProviderError("PROVIDER_RATE_LIMIT", "Upstream HTTP 429", True)
        if response.status_code >= 500:
            raise ProviderError("PROVIDER_ERROR", f"Upstream HTTP {response.status_code}", True)
        if response.status_code >= 400:
            raise ProviderError("INVALID_REQUEST", f"Upstream HTTP {response.status_code}", False)
        body = response.json()
        choice = body["choices"][0]["message"]["content"]
        usage = body.get("usage", {})
        return ProviderResponse(
            content=str(choice),
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            latency_ms=latency_ms,
            ttft_ms=latency_ms * 0.4,
            simulated=False,
            provider_name=f"openai-compatible:{model.deployment_environment.value}",
        )