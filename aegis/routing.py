"""Two-phase routing: policy eligibility filter (phase 1) then scoring (phase 2).

Cost and latency can never override data-security constraints because the
candidate set is produced exclusively by the policy engine.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .domain import LATENCY_TIER_VALUE, PolicyDecision, RoutingDecision, utc_now
from .registry import ModelRegistry

STRATEGIES = {
    "lowest_cost",
    "lowest_latency",
    "highest_capability",
    "balanced",
    "explicit",
    "capacity_aware",
}


class RoutingEngine:
    def __init__(self, rules_path: Path, registry: ModelRegistry) -> None:
        self.registry = registry
        rules = yaml.safe_load(Path(rules_path).read_text(encoding="utf-8"))
        self.weights: dict[str, float] = {
            "cost": float(rules.get("weights", {}).get("cost", 0.35)),
            "latency": float(rules.get("weights", {}).get("latency", 0.30)),
            "capacity": float(rules.get("weights", {}).get("capacity", 0.15)),
            "capability": float(rules.get("weights", {}).get("capability", 0.20)),
        }
        total = sum(self.weights.values())
        if total <= 0:
            raise ValueError("routing weights must sum to a positive value")
        self.weights = {k: v / total for k, v in self.weights.items()}

    @staticmethod
    def _effective_cost(model: Any) -> float:
        return (
            model.estimated_input_cost_per_1k_tokens + model.estimated_output_cost_per_1k_tokens
        ) / 2.0

    @staticmethod
    def _latency_value(model: Any) -> float:
        return LATENCY_TIER_VALUE.get(model.latency_tier, 0.5)

    def _score(
        self,
        model: Any,
        cost_min: float,
        cost_span: float,
        cap_max: int,
        required_capability: int,
        available_ratio: float,
    ) -> dict[str, float]:
        """Higher score is better. Each penalty is normalised into [0, 1]."""
        norm_cost = (self._effective_cost(model) - cost_min) / cost_span if cost_span else 0.0
        norm_latency = self._latency_value(model)
        norm_capability = model.capability_tier / cap_max if cap_max else 0.0
        capacity_penalty = 1.0 - available_ratio
        parts = {
            "cost_penalty": norm_cost,
            "latency_penalty": norm_latency,
            "capacity_penalty": capacity_penalty,
            "capability_cost": norm_capability,
        }
        weighted = (
            self.weights["cost"] * norm_cost
            + self.weights["latency"] * norm_latency
            + self.weights["capacity"] * capacity_penalty
            + self.weights["capability"] * norm_capability
        )
        # Right-sized capability is rewarded: a large over-provisioned model is
        # penalised only through the capability cost term, never through policy.
        parts["over_provision_penalty"] = max(0, model.capability_tier - required_capability) / max(
            cap_max, 1
        )
        parts["total"] = 1.0 - weighted
        return parts

    def rank(
        self,
        policy_decision: PolicyDecision,
        strategy: str = "balanced",
        required_capability: int = 1,
        available_capacity: dict[str, float] | None = None,
    ) -> list[dict[str, Any]]:
        if strategy not in STRATEGIES:
            raise ValueError(f"unknown routing strategy: {strategy}")
        if not policy_decision.allowed:
            return []
        capacity = available_capacity or {}
        models: list[Any] = []
        for mid in policy_decision.eligible_model_ids:
            found = self.registry.get(mid)
            if found is not None:
                models.append(found)
        if strategy == "explicit" and policy_decision.selected_model:
            selected = self.registry.get(policy_decision.selected_model)
            models = [selected] if selected else []

        costs = [self._effective_cost(m) for m in models]
        cost_min, cost_max = (min(costs), max(costs)) if costs else (0.0, 0.0)
        cost_span = cost_max - cost_min
        cap_max = max((m.capability_tier for m in models), default=1)

        ranked: list[dict[str, Any]] = []
        for model in models:
            ratio = min(1.0, max(0.0, capacity.get(model.model_id, 1.0)))
            breakdown = self._score(
                model, cost_min, cost_span, cap_max, required_capability, ratio
            )
            ranked.append(
                {
                    "model_id": model.model_id,
                    "environment": model.deployment_environment.value,
                    "capability_tier": model.capability_tier,
                    "latency_tier": model.latency_tier,
                    "effective_cost": round(self._effective_cost(model), 6),
                    "simulated": model.simulated,
                    "available_ratio": round(ratio, 3),
                    "score": round(breakdown["total"], 6),
                    "score_breakdown": {k: round(v, 6) for k, v in breakdown.items()},
                    "reason": self._explain_strategy(strategy, model, breakdown),
                }
            )

        if strategy == "lowest_cost":
            ranked.sort(key=lambda r: (r["effective_cost"], r["model_id"]))
        elif strategy == "lowest_latency":
            ranked.sort(
                key=lambda r: (LATENCY_TIER_VALUE.get(r["latency_tier"], 0.5), r["model_id"])
            )
        elif strategy == "highest_capability":
            ranked.sort(key=lambda r: (-r["capability_tier"], r["model_id"]))
        elif strategy == "capacity_aware":
            ranked.sort(key=lambda r: (-r["available_ratio"], -r["score"], r["model_id"]))
        else:  # balanced and explicit: score desc, deterministic tie-break by id
            ranked.sort(key=lambda r: (-r["score"], r["model_id"]))
        return ranked

    @staticmethod
    def _explain_strategy(strategy: str, model: Any, breakdown: dict[str, float]) -> str:
        if strategy == "lowest_cost":
            return "cheapest eligible deployment (illustrative cost configuration)"
        if strategy == "lowest_latency":
            return f"lowest latency tier ({model.latency_tier}) among eligible deployments"
        if strategy == "highest_capability":
            return f"highest capability tier ({model.capability_tier}) among eligible deployments"
        if strategy == "capacity_aware":
            return f"available capacity ratio {breakdown['capacity_penalty']:.2f} penalty"
        if strategy == "explicit":
            return "explicit client-selected approved model"
        return (
            f"balanced score {breakdown['total']:.3f} "
            f"(cost/latency/capacity/capability weighted)"
        )

    def route(
        self,
        policy_decision: PolicyDecision,
        strategy: str = "balanced",
        required_capability: int = 1,
        available_capacity: dict[str, float] | None = None,
    ) -> RoutingDecision:
        ranked = self.rank(policy_decision, strategy, required_capability, available_capacity)
        if not ranked:
            return RoutingDecision(
                selected_model_id=None,
                selected_environment=None,
                strategy=strategy,
                explanation="No eligible model after policy evaluation; routing refused.",
                decision_timestamp=utc_now(),
            )
        winner = ranked[0]
        return RoutingDecision(
            selected_model_id=winner["model_id"],
            selected_environment=winner["environment"],
            strategy=strategy,
            explanation=(
                f"Selected {winner['model_id']} ({winner['environment']}) using {strategy}: "
                f"{winner['reason']}. {len(ranked)} eligible candidate(s)."
            ),
            ranked_candidates=ranked,
            eligible_count=len(ranked),
            decision_timestamp=utc_now(),
        )