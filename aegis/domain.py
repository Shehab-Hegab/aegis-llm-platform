"""Domain types shared by policy, routing, providers and API layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class DataClass(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class Environment(str, Enum):
    ON_PREMISE = "ON_PREMISE"
    PRIVATE_CLOUD = "PRIVATE_CLOUD"
    REGIONAL_PROVIDER = "REGIONAL_PROVIDER"
    AWS_BEDROCK = "AWS_BEDROCK"
    AZURE_AI_FOUNDRY = "AZURE_AI_FOUNDRY"
    MOCK = "MOCK"


class Health(str, Enum):
    HEALTHY = "HEALTHY"
    DEGRADED = "DEGRADED"
    UNHEALTHY = "UNHEALTHY"


# Trust ranking used for policy-safe fallback: higher = more trusted for
# sensitive workloads. A fallback may never move to a lower-trust environment.
ENVIRONMENT_TRUST: dict[Environment, int] = {
    Environment.ON_PREMISE: 5,
    Environment.PRIVATE_CLOUD: 4,
    Environment.MOCK: 3,
    Environment.REGIONAL_PROVIDER: 2,
    Environment.AWS_BEDROCK: 1,
    Environment.AZURE_AI_FOUNDRY: 1,
}

LATENCY_TIER_VALUE: dict[str, float] = {"low": 0.20, "medium": 0.50, "high": 0.90}


@dataclass
class ModelRecord:
    """A single approved-or-candidate deployment in the Model Garden."""

    model_id: str
    display_name: str
    provider: str
    deployment_environment: Environment
    model_family: str = "unknown"
    model_version: str = "unknown"
    endpoint_reference: str = ""
    enabled: bool = True
    approved: bool = False
    supported_tasks: list[str] = field(default_factory=lambda: ["chat"])
    maximum_context_length: int = 4096
    input_modalities: list[str] = field(default_factory=lambda: ["text"])
    output_modalities: list[str] = field(default_factory=lambda: ["text"])
    data_classification_allowed: list[DataClass] = field(default_factory=list)
    permitted_regions: list[str] = field(default_factory=list)
    residency_constraints: dict[str, Any] = field(default_factory=dict)
    estimated_input_cost_per_1k_tokens: float = 0.0
    estimated_output_cost_per_1k_tokens: float = 0.0
    latency_tier: str = "medium"
    capability_tier: int = 1
    quantization: str = "none"
    gpu_memory_requirement_gb: float = 0.0
    maximum_concurrency: int = 1
    health_status: Health = Health.HEALTHY
    fallback_eligible: bool = True
    simulated: bool = True
    base_latency_ms: float = 25.0
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ModelRecord:
        data = dict(raw)
        data["deployment_environment"] = Environment(str(data["deployment_environment"]))
        data["health_status"] = Health(str(data.get("health_status", "HEALTHY")))
        data["data_classification_allowed"] = [
            DataClass(str(c)) for c in data.get("data_classification_allowed", [])
        ]
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "display_name": self.display_name,
            "provider": self.provider,
            "deployment_environment": self.deployment_environment.value,
            "model_family": self.model_family,
            "model_version": self.model_version,
            "endpoint_reference": self.endpoint_reference,
            "enabled": self.enabled,
            "approved": self.approved,
            "supported_tasks": self.supported_tasks,
            "maximum_context_length": self.maximum_context_length,
            "input_modalities": self.input_modalities,
            "output_modalities": self.output_modalities,
            "data_classification_allowed": [c.value for c in self.data_classification_allowed],
            "permitted_regions": self.permitted_regions,
            "residency_constraints": self.residency_constraints,
            "estimated_input_cost_per_1k_tokens": self.estimated_input_cost_per_1k_tokens,
            "estimated_output_cost_per_1k_tokens": self.estimated_output_cost_per_1k_tokens,
            "latency_tier": self.latency_tier,
            "capability_tier": self.capability_tier,
            "quantization": self.quantization,
            "gpu_memory_requirement_gb": self.gpu_memory_requirement_gb,
            "maximum_concurrency": self.maximum_concurrency,
            "health_status": self.health_status.value,
            "fallback_eligible": self.fallback_eligible,
            "simulated": self.simulated,
            "base_latency_ms": self.base_latency_ms,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


@dataclass
class PolicyDecision:
    allowed: bool
    reason_code: str
    explanation: str
    eligible_model_ids: list[str] = field(default_factory=list)
    selected_model: str | None = None
    selected_environment: str | None = None
    rejected_candidates: list[dict[str, str]] = field(default_factory=list)
    policy_version: str = "unknown"
    decision_timestamp: str = field(default_factory=utc_now)
    tenant_id: str = ""
    data_classification: str = ""
    requested_task: str = "chat"
    requested_model: str | None = None
    permitted_regions: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "allowed": self.allowed,
            "reason_code": self.reason_code,
            "explanation": self.explanation,
            "eligible_model_ids": self.eligible_model_ids,
            "selected_model": self.selected_model,
            "selected_environment": self.selected_environment,
            "rejected_candidates": self.rejected_candidates,
            "policy_version": self.policy_version,
            "decision_timestamp": self.decision_timestamp,
            "tenant_id": self.tenant_id,
            "data_classification": self.data_classification,
            "requested_task": self.requested_task,
            "requested_model": self.requested_model,
            "permitted_regions": self.permitted_regions,
        }


@dataclass
class RoutingDecision:
    selected_model_id: str | None
    selected_environment: str | None
    strategy: str
    explanation: str
    ranked_candidates: list[dict[str, Any]] = field(default_factory=list)
    eligible_count: int = 0
    decision_timestamp: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_model_id": self.selected_model_id,
            "selected_environment": self.selected_environment,
            "strategy": self.strategy,
            "explanation": self.explanation,
            "ranked_candidates": self.ranked_candidates,
            "eligible_count": self.eligible_count,
            "decision_timestamp": self.decision_timestamp,
        }


@dataclass
class CompletionRequest:
    messages: list[dict[str, str]]
    data_classification: str = "PUBLIC"
    requested_task: str = "chat"
    required_capability: int = 1
    permitted_regions: list[str] = field(default_factory=list)
    requested_model: str | None = None
    routing_strategy: str = "balanced"
    max_tokens: int = 128
    tenant_id: str = "sandbox"
    request_id: str = ""

    @property
    def prompt_text(self) -> str:
        return " ".join(str(m.get("content", "")) for m in self.messages)


@dataclass
class CompletionResponse:
    id: str
    content: str
    model: str
    environment: str
    simulated: bool
    usage: dict[str, int]
    latency_ms: float
    ttft_ms: float
    fallback_used: bool
    fallback_chain: list[str]
    attempts: int
    policy: dict[str, Any]
    routing: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "object": "chat.completion",
            "created": int(datetime.now(UTC).timestamp()),
            "choices": [
                {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": self.content}}
            ],
            "model": self.model,
            "usage": self.usage,
            "aegis": {
                "environment": self.environment,
                "simulated": self.simulated,
                "latency_ms": round(self.latency_ms, 2),
                "ttft_ms": round(self.ttft_ms, 2),
                "fallback_used": self.fallback_used,
                "fallback_chain": self.fallback_chain,
                "attempts": self.attempts,
                "policy": self.policy,
                "routing": self.routing,
            },
        }