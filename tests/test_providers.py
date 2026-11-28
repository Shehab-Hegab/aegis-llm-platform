"""Provider contract tests; cloud adapters are disabled by default."""

from __future__ import annotations

import pytest

from aegis.domain import CompletionRequest, Environment, ModelRecord
from aegis.providers import (
    AdapterDisabled,
    AzureFoundryAdapter,
    BedrockAdapter,
    MockProvider,
    OpenAICompatibleProvider,
)
from aegis.providers.base import ProviderError


def model(env: Environment = Environment.MOCK) -> ModelRecord:
    return ModelRecord(
        model_id="mock-echo", display_name="Mock", provider="mock",
        deployment_environment=env, approved=True,
        data_classification_allowed=[], permitted_regions=["us"], base_latency_ms=3.0,
    )


def request() -> CompletionRequest:
    return CompletionRequest(messages=[{"role": "user", "content": "hello"}], request_id="r1")


def test_mock_is_deterministic() -> None:
    provider = MockProvider()
    a = provider.complete(request(), model())
    b = provider.complete(request(), model())
    assert a.content == b.content
    assert a.simulated is True and a.input_tokens == 1


def test_mock_failure_modes() -> None:
    provider = MockProvider()
    provider.configure("mock-echo", "rate_limit", calls=1)
    with pytest.raises(ProviderError) as exc:
        provider.complete(request(), model())
    assert exc.value.reason_code == "PROVIDER_RATE_LIMIT"
    assert provider.complete(request(), model()).simulated


def test_cloud_and_real_adapters_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AEGIS_ENABLE_REAL_ENDPOINTS", raising=False)
    monkeypatch.delenv("AEGIS_ENABLE_BEDROCK", raising=False)
    monkeypatch.delenv("AEGIS_ENABLE_AZURE_FOUNDRY", raising=False)
    for adapter in (OpenAICompatibleProvider(), BedrockAdapter(), AzureFoundryAdapter()):
        with pytest.raises(AdapterDisabled):
            adapter.complete(request(), model(Environment.PRIVATE_CLOUD))


def test_invalid_failure_mode() -> None:
    with pytest.raises(ValueError):
        MockProvider().configure("mock-echo", "nonsense")