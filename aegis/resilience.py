"""Retries, circuit breaker and policy-safe fallback.

Every fallback candidate is re-checked against the original policy decision and
may never move to a lower-trust environment. If no safe candidate exists the
system fails closed with an informative reason code.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Any

from .domain import (
    ENVIRONMENT_TRUST,
    CompletionRequest,
    CompletionResponse,
    Environment,
    ModelRecord,
    PolicyDecision,
    RoutingDecision,
    utc_now,
)
from .policy import PolicyEngine
from .providers.base import Provider, ProviderError
from .providers.mock import MockProvider


class CircuitState(str, Enum):
    CLOSED = "CLOSED"
    OPEN = "OPEN"
    HALF_OPEN = "HALF_OPEN"


class CircuitOpenError(Exception):
    pass


class FailClosedError(Exception):
    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.message = message


class CircuitBreaker:
    def __init__(
        self,
        failure_threshold: int = 3,
        cooldown_s: float = 20.0,
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.failure_threshold = failure_threshold
        self.cooldown_s = cooldown_s
        self.clock = clock or time.monotonic
        self.state = CircuitState.CLOSED
        self.failures = 0
        self.opened_at = 0.0

    def before_call(self) -> None:
        if self.state is CircuitState.OPEN:
            if self.clock() - self.opened_at >= self.cooldown_s:
                self.state = CircuitState.HALF_OPEN
            else:
                raise CircuitOpenError("circuit breaker is OPEN")

    def on_success(self) -> None:
        self.state = CircuitState.CLOSED
        self.failures = 0

    def on_failure(self) -> None:
        self.failures += 1
        if self.failures >= self.failure_threshold:
            self.state = CircuitState.OPEN
            self.opened_at = self.clock()

    def as_dict(self) -> dict[str, Any]:
        return {
            "state": self.state.value,
            "failures": self.failures,
            "cooldown_s": self.cooldown_s,
        }


class RetryPolicy:
    def __init__(
        self,
        max_attempts: int = 3,
        base_delay_s: float = 0.01,
        jitter_s: float = 0.0,
        sleeper: Callable[[float], None] | None = None,
        rng: Callable[[], float] | None = None,
    ) -> None:
        self.max_attempts = max_attempts
        self.base_delay_s = base_delay_s
        self.jitter_s = jitter_s
        self.sleeper = sleeper or time.sleep
        self.rng = rng or random.random
        self.attempts_made = 0

    def call(self, fn: Callable[[], Any]) -> Any:
        last: Exception | None = None
        for attempt in range(self.max_attempts):
            self.attempts_made = attempt + 1
            try:
                return fn()
            except ProviderError as exc:
                last = exc
                if not exc.retryable or attempt == self.max_attempts - 1:
                    raise
                delay = self.base_delay_s * (2**attempt) + self.jitter_s * self.rng()
                self.sleeper(delay)
        raise last or RuntimeError("retry policy exhausted")


@dataclass
class DispatchResult:
    response: CompletionResponse
    attempts: int
    fallback_chain: list[str]
    failed_candidates: list[dict[str, str]]


class ResilientDispatcher:
    def __init__(
        self,
        providers: dict[Environment, Provider],
        policy_engine: PolicyEngine,
        metrics: Any = None,
        retry_policy: RetryPolicy | None = None,
        mock: MockProvider | None = None,
    ) -> None:
        self.providers = providers
        self.policy = policy_engine
        self.metrics = metrics
        self.retry_policy = retry_policy or RetryPolicy()
        self.mock = mock
        self.breakers: dict[str, CircuitBreaker] = {}

    def _breaker(self, model_id: str) -> CircuitBreaker:
        if model_id not in self.breakers:
            self.breakers[model_id] = CircuitBreaker()
        return self.breakers[model_id]

    def dispatch(
        self,
        request: CompletionRequest,
        policy_decision: PolicyDecision,
        routing_decision: RoutingDecision,
    ) -> DispatchResult:
        if not policy_decision.allowed or not routing_decision.selected_model_id:
            raise FailClosedError(
                "POLICY_DENIED", "Request was denied by policy; no inference performed."
            )
        registry = self.policy.registry
        primary_id = routing_decision.selected_model_id
        ranked = [c["model_id"] for c in routing_decision.ranked_candidates]
        if primary_id not in ranked:
            ranked.insert(0, primary_id)
        failed: list[dict[str, str]] = []
        chain: list[str] = []
        attempts_total = 0
        primary = registry.get(primary_id)
        if primary is None:
            raise FailClosedError("MODEL_NOT_FOUND", "Selected model disappeared from registry.")

        for index, candidate_id in enumerate(ranked):
            model = registry.get(candidate_id)
            if model is None:
                continue
            if not self._safe_fallback(primary, model, policy_decision, request, index):
                failed.append({"model_id": candidate_id, "reason_code": "UNSAFE_FALLBACK"})
                if self.metrics:
                    self.metrics.inc("aegis_unsafe_fallback_total", {"from": primary_id, "to": candidate_id})
                continue
            breaker = self._breaker(candidate_id)
            try:
                breaker.before_call()
                provider = self.providers[model.deployment_environment]
                from functools import partial

                response = self.retry_policy.call(partial(provider.complete, request, model))
                attempts_total += self.retry_policy.attempts_made
                breaker.on_success()
                if self.metrics:
                    self.metrics.inc(
                        "aegis_requests_total",
                        {
                            "model_id": candidate_id,
                            "environment": model.deployment_environment.value,
                            "outcome": "success",
                        },
                    )
                    self.metrics.observe(
                        "aegis_request_duration_seconds",
                        {"model_id": candidate_id, "environment": model.deployment_environment.value},
                        response.latency_ms / 1000.0,
                    )
                    self.metrics.inc_tokens(candidate_id, response.input_tokens, response.output_tokens)
                    cost = self._estimate_cost(model, response)
                    self.metrics.inc_cost(request.tenant_id, candidate_id, cost)
                result = CompletionResponse(
                    id=request.request_id or utc_now(),
                    content=response.content,
                    model=candidate_id,
                    environment=model.deployment_environment.value,
                    simulated=response.simulated,
                    usage={
                        "prompt_tokens": response.input_tokens,
                        "completion_tokens": response.output_tokens,
                        "total_tokens": response.input_tokens + response.output_tokens,
                    },
                    latency_ms=response.latency_ms,
                    ttft_ms=response.ttft_ms,
                    fallback_used=bool(chain),
                    fallback_chain=chain,
                    attempts=attempts_total,
                    policy=policy_decision.to_dict(),
                    routing=routing_decision.to_dict(),
                )
                return DispatchResult(result, attempts_total, chain, failed)
            except CircuitOpenError:
                failed.append({"model_id": candidate_id, "reason_code": "CIRCUIT_OPEN"})
                if self.metrics:
                    self.metrics.inc("aegis_circuit_breaker_opens_total", {"model_id": candidate_id})
            except ProviderError as exc:
                breaker.on_failure()
                failed.append({"model_id": candidate_id, "reason_code": exc.reason_code})
                attempts_total += self.retry_policy.attempts_made
                if self.metrics:
                    self.metrics.inc(
                        "aegis_provider_errors_total",
                        {"model_id": candidate_id, "reason": exc.reason_code},
                    )
                    if exc.reason_code == "PROVIDER_RATE_LIMIT":
                        self.metrics.inc("aegis_http_429_total", {"model_id": candidate_id})
                    if exc.reason_code == "PROVIDER_TIMEOUT":
                        self.metrics.inc("aegis_timeout_total", {"model_id": candidate_id})
                    self.metrics.inc("aegis_retries_total", {"model_id": candidate_id})
                if chain:
                    if self.metrics:
                        self.metrics.inc(
                            "aegis_fallback_failures_total", {"model_id": candidate_id}
                        )
                chain.append(candidate_id)
        if self.metrics:
            self.metrics.inc(
                "aegis_requests_total",
                {"model_id": primary_id, "environment": primary.deployment_environment.value, "outcome": "failure"},
            )
        raise FailClosedError(
            "NO_SAFE_FALLBACK",
            "All eligible deployments failed or were unsafe; request failed closed. "
            f"Tried: {', '.join(chain) or 'none'}.",
        )

    @staticmethod
    def _safe_fallback(
        primary: ModelRecord,
        candidate: ModelRecord,
        policy: PolicyDecision,
        request: CompletionRequest,
        index: int,
    ) -> bool:
        if index == 0:
            return True
        if not candidate.fallback_eligible:
            return False
        if candidate.model_id not in policy.eligible_model_ids:
            return False
        # The policy re-check above is authoritative: a candidate is never
        # considered unless it passed the same classification/region/task/tenant
        # rules as the primary. The extra guard below forbids downgrading the
        # environment TRUST TIER for sensitive data even if a (mis)configuration
        # of the classification rules would otherwise allow it.
        primary_trust = ENVIRONMENT_TRUST.get(primary.deployment_environment, 0)
        candidate_trust = ENVIRONMENT_TRUST.get(candidate.deployment_environment, 0)
        if request.data_classification == "RESTRICTED":
            return (
                candidate.deployment_environment is Environment.ON_PREMISE
                and bool(candidate.residency_constraints.get("restricted_approved", False))
                and candidate_trust >= primary_trust
            )
        if request.data_classification == "CONFIDENTIAL":
            return (
                candidate.deployment_environment
                in {Environment.ON_PREMISE, Environment.PRIVATE_CLOUD, Environment.MOCK}
                and candidate_trust >= ENVIRONMENT_TRUST[Environment.MOCK]
            )
        return True

    @staticmethod
    def _estimate_cost(model: ModelRecord, response: Any) -> float:
        return (
            response.input_tokens / 1000.0 * model.estimated_input_cost_per_1k_tokens
            + response.output_tokens / 1000.0 * model.estimated_output_cost_per_1k_tokens
        )