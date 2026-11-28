"""Request schemas for the Aegis API."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator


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

    @field_validator("messages")
    @classmethod
    def ensure_messages(cls, value: list[dict[str, str]]) -> list[dict[str, str]]:
        return value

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
    tenant_id: str = "sandbox"


class ReliabilityInjectRequest(BaseModel):
    model_id: str
    mode: str = "error"
    calls: int = 0
    extra_latency_ms: float = 0.0

    @field_validator("mode")
    @classmethod
    def valid_mode(cls, value: str) -> str:
        if value not in {"none", "timeout", "rate_limit", "error", "capacity"}:
            raise ValueError("mode must be one of none, timeout, rate_limit, error, capacity")
        return value


class ModelCreateRequest(BaseModel):
    model: dict[str, Any]