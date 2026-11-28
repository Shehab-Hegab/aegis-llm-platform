"""Common provider interface shared by mock, vLLM/OpenAI and cloud adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from ..domain import CompletionRequest, ModelRecord


class ProviderError(Exception):
    def __init__(self, reason_code: str, message: str, retryable: bool = True) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.message = message
        self.retryable = retryable


class AdapterDisabled(ProviderError):
    def __init__(self, provider: str) -> None:
        super().__init__(
            "ADAPTER_DISABLED",
            f"{provider} adapter is disabled by default; configure credentials to enable it.",
            retryable=False,
        )


@dataclass
class ProviderResponse:
    content: str
    input_tokens: int
    output_tokens: int
    latency_ms: float
    ttft_ms: float
    simulated: bool
    provider_name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "content": self.content,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "latency_ms": self.latency_ms,
            "ttft_ms": self.ttft_ms,
            "simulated": self.simulated,
            "provider_name": self.provider_name,
        }


class Provider(ABC):
    """A minimal, testable inference provider contract."""

    name: str = "base"

    @abstractmethod
    def complete(self, request: CompletionRequest, model: ModelRecord) -> ProviderResponse:
        """Execute one completion attempt or raise ProviderError."""

    def health(self) -> dict[str, Any]:
        return {"provider": self.name, "status": "UP"}


def estimate_tokens(text: str) -> int:
    """Deterministic approximate token count for synthetic traffic and mocks."""
    return max(1, round(len(text) / 4))