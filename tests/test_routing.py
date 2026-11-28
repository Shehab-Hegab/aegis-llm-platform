"""Routing: deterministic, explainable, policy-bounded."""

from __future__ import annotations

import pytest

from aegis.policy import PolicyEngine
from aegis.routing import STRATEGIES, RoutingEngine


def test_all_strategies_are_deterministic(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    for strategy in sorted(STRATEGIES):
        first = routing.route(decision, strategy=strategy)
        second = routing.route(decision, strategy=strategy)
        # Determinism is about the decision, not the wall-clock timestamp.
        assert first.selected_model_id == second.selected_model_id, strategy
        assert first.ranked_candidates == second.ranked_candidates, strategy
        assert first.selected_model_id is not None
        assert first.explanation


def test_lowest_cost_prefers_cheap_onprem(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    winner = routing.route(decision, strategy="lowest_cost")
    assert winner.selected_model_id == "onprem-llama31-8b"
    assert winner.ranked_candidates[0]["effective_cost"] < winner.ranked_candidates[-1]["effective_cost"]


def test_lowest_latency_uses_latency_tiers(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("sandbox", "PUBLIC")
    ranked = routing.rank(decision, strategy="lowest_latency")
    assert [r["model_id"] for r in ranked] == ["mock-echo", "mock-slow"]
    assert [r["latency_tier"] for r in ranked] == ["low", "high"]


def test_highest_capability(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    winner = routing.route(decision, strategy="highest_capability")
    assert winner.ranked_candidates[0]["capability_tier"] == 4


def test_capacity_aware_avoids_exhausted_model(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    winner = routing.route(
        decision, strategy="capacity_aware", available_capacity={"onprem-llama31-8b": 0.05}
    )
    assert winner.selected_model_id == "private-gpt4o-mini"
    assert winner.ranked_candidates[0]["available_ratio"] == 1.0


def test_explicit_strategy_uses_client_model_only(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request(
        "acme-retail", "PUBLIC", requested_model="private-gpt4o-mini"
    )
    winner = routing.route(decision, strategy="explicit")
    assert winner.eligible_count == 1
    assert winner.selected_model_id == "private-gpt4o-mini"


def test_denied_policy_gives_no_route(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "RESTRICTED")
    winner = routing.route(decision)
    assert winner.selected_model_id is None
    assert winner.eligible_count == 0


def test_cost_never_overrides_residency(policy: PolicyEngine, routing: RoutingEngine, registry) -> None:
    registry.patch(
        "private-gpt4o-mini",
        {"estimated_input_cost_per_1k_tokens": 0.0, "estimated_output_cost_per_1k_tokens": 0.0},
    )
    decision = policy.evaluate_request("acme-retail", "CONFIDENTIAL")
    winner = routing.route(decision, strategy="lowest_cost")
    assert winner.selected_environment in {"ON_PREMISE", "PRIVATE_CLOUD"}
    assert winner.selected_model_id not in {"aws-bedrock-nova-lite", "azure-foundry-phi4"}


def test_invalid_strategy_rejected(policy: PolicyEngine, routing: RoutingEngine) -> None:
    decision = policy.evaluate_request("acme-retail", "PUBLIC")
    with pytest.raises(ValueError):
        routing.rank(decision, strategy="magic")