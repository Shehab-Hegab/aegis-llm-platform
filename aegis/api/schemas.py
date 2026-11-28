"""Request schemas for the Aegis API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from ..routing import STRATEGIES


class ChatRequest(BaseModel):
    messages: list[dict[str, str]] = Field(default_factory=list)
    prompt: str | None = None
    data_classification: str = "PUBLIC"
    task: str = "chat"
    required_capability: int = Field(default=1, ge=1, le=5)
    permitted_regions: list[str] = Field(default_factory=list)
    model: str | None = None
    routing_strategy: str = "balanced"
    max_tokens: int = Field(default=128, ge=1, le=4096)

    @field_validator("routing_strategy")
    @classmethod
    def valid_strategy(cls, value: str) -> str:
        if value not in STRATEGIES:
            raise ValueError(f"routing_strategy must be one of {sorted(STRATEGIES)}")
        return value

    @model_validator(mode="after")
    def has_prompt_content(self) -> ChatRequest:
        messages = self.resolved_messages()
        if not any(str(m.get("content", "")).strip() for m in messages):
            raise ValueError("a non-empty prompt or message content is required")
        return self

    def resolved_messages(self) -> list[dict[str, str]]:
        if self.messages:
            return self.messages
        return [{"role": "user", "content": self.prompt or ""}]


class PolicyRequest(BaseModel):
    data_classification: str = "PUBLIC"
    task: str = "chat"
    required_capability: int = Field(default=1, ge=1, le=5)
    permitted_regions: list[str] = Field(default_factory=list)
    model: str | None = None
    # Deliberately ignored by the API: the tenant is derived from the API key.
    tenant_id: str = Field(default="sandbox", description="Ignored; tenant comes from X-API-Key")


class ReliabilityInjectRequest(BaseModel):
    model_id: str
    mode: str = "error"
    calls: int = Field(default=0, ge=0)
    extra_latency_ms: float = Field(default=0.0, ge=0.0)

    @field_validator("mode")
    @classmethod
    def valid_mode(cls, value: str) -> str:
        if value not in {"none", "timeout", "rate_limit", "error", "capacity"}:
            raise ValueError("mode must be one of none, timeout, rate_limit, error, capacity")
        return value


class ModelCreateRequest(BaseModel):
    model: dict[str, Any]