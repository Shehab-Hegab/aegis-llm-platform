"""Retry, circuit breaker and policy-safe fallback behaviour."""

from __future__ import annotations

import pytest

from aegis.domain import CompletionRequest, Environment
from aegis.metrics import Metrics
from aegis.policy import PolicyEngine
from aegis.providers.base import ProviderError
from aegis.providers.mock import MockProvider
from aegis.resilience import (
    CircuitBreaker,
    CircuitOpenError,
    CircuitState,
    FailClosedError,
    ResilientDispatcher,
    RetryPolicy,
)
from aegis.routing import RoutingEngine


def _request(classification: str = "PUBLIC", tenant: str = "acme-retail") -> CompletionRequest:
    return CompletionRequest(
        messages=[{"role": "user", "content": "test request"}],
        data_classification=classification,
        tenant_id=tenant,
        request_id="test-req",
    )


def _dispatcher(policy: PolicyEngine, metrics: Metrics | None = None) -> ResilientDispatcher:
    mock = MockProvider()
    return ResilientDispatcher(
        providers={env: mock for env in Environment},
        policy_engine=policy,
        metrics=metrics,
        retry_policy=RetryPolicy(max_attempts=2, base_delay_s=0.0, sleeper=lambda _: None),
        mock=mock,
    )


def test_retry_uses_exponential_backoff_and_bounded_attempts() -> None:
    sleeps: list[float] = []
    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise ProviderError("PROVIDER_ERROR", "boom")
        return "ok"

    retry = RetryPolicy(max_attempts=3, base_delay_s=0.01, jitter_s=0.0, sleeper=sleeps.append, rng=lambda: 0.5)
    assert retry.call(flaky) == "ok"
    assert calls["n"] == 3
    assert sleeps == [0.01, 0.02]


def test_non_retryable_error_stops_immediately() -> None:
    calls = {"n": 0}

    def fail() -> None:
        calls["n"] += 1
        raise ProviderError("INVALID_REQUEST", "bad payload", retryable=False)

    with pytest.raises(ProviderError):
        RetryPolicy(max_attempts=5, sleeper=lambda _: None).call(fail)
    assert calls["n"] == 1


def test_circuit_breaker_states() -> None:
    now = [0.0]
    breaker = CircuitBreaker(failure_threshold=2, cooldown_s=10.0, clock=lambda: now[0])
    breaker.before_call()
    breaker.on_failure()
    breaker.on_failure()
    assert breaker.state is CircuitState.OPEN
    with pytest.raises(CircuitOpenError):
        breaker.before_call()
    now[0] = 11.0
    breaker.before_call()
    assert breaker.state is CircuitState.HALF_OPEN
    breaker.on_success()
    assert breaker.state is CircuitState.CLOSED


def test_happy_path_dispatch(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    route = routing.route(decision, strategy="lowest_cost")
    result = _dispatcher(policy).dispatch(_request(), decision, route)
    assert result.response.simulated is True
    assert result.response.content.startswith("[SIMULATED")
    assert result.failed_candidates == []


def test_failure_triggers_allowed_fallback(policy: PolicyEngine, routing: RoutingEngine) -> None:
    dispatcher = _dispatcher(policy)
    dispatcher.mock.configure("onprem-llama31-8b", "error", calls=2)
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    route = routing.route(decision, strategy="lowest_cost")
    result = dispatcher.dispatch(_request(), decision, route)
    assert result.response.fallback_used is True
    assert result.response.model == "private-gpt4o-mini"
    assert result.failed_candidates[0]["reason_code"] == "PROVIDER_ERROR"


def test_confidential_request_never_falls_back_to_regional(
    policy: PolicyEngine, routing: RoutingEngine
) -> None:
    metrics = Metrics()
    dispatcher = _dispatcher(policy, metrics)
    dispatcher.mock.configure("onprem-llama31-8b", "error", calls=2)
    dispatcher.mock.configure("private-gpt4o-mini", "error", calls=2)
    decision = policy.evaluate_request("acme-retail", "CONFIDENTIAL")
    route = routing.route(decision, strategy="lowest_cost")
    route.ranked_candidates.append(
        {
            "model_id": "regional-claude-haiku", "environment": "REGIONAL_PROVIDER",
            "capability_tier": 4, "latency_tier": "low", "effective_cost": 0.0,
            "simulated": True, "available_ratio": 1.0, "score": 0.9,
            "score_breakdown": {}, "reason": "injected unsafe candidate",
        }
    )
    with pytest.raises(FailClosedError) as exc:
        dispatcher.dispatch(_request("CONFIDENTIAL"), decision, route)
    assert exc.value.reason_code == "NO_SAFE_FALLBACK"
    assert metrics.sample(
        "aegis_unsafe_fallback_total",
        {"from": "onprem-llama31-8b", "to": "regional-claude-haiku"},
    ) == 1


def test_no_safe_fallback_fails_closed(policy: PolicyEngine, routing: RoutingEngine) -> None:
    dispatcher = _dispatcher(policy)
    dispatcher.mock.configure("onprem-restricted-mistral", "timeout", calls=3)
    decision = policy.evaluate_request("health-north", "RESTRICTED")
    route = routing.route(decision)
    with pytest.raises(FailClosedError) as exc:
        dispatcher.dispatch(_request("RESTRICTED", "health-north"), decision, route)
    assert exc.value.reason_code == "NO_SAFE_FALLBACK"


def test_rate_limit_and_capacity_errors_are_retried(policy: PolicyEngine, routing: RoutingEngine) -> None:
    metrics = Metrics()
    dispatcher = _dispatcher(policy, metrics)
    dispatcher.mock.configure("mock-echo", "rate_limit", calls=2)
    decision = policy.evaluate_request("sandbox", "PUBLIC")
    route = routing.route(decision, strategy="lowest_cost")
    result = dispatcher.dispatch(_request("PUBLIC", "sandbox"), decision, route)
    assert result.response.model == "mock-slow"
    assert metrics.sample("aegis_http_429_total", {"model_id": "mock-echo"}) == 1