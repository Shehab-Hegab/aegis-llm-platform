"""Provider abstraction: all providers share one completion interface."""
from .base import AdapterDisabled, Provider, ProviderError, ProviderResponse
from .cloud import AzureFoundryAdapter, BedrockAdapter
from .mock import MockProvider
from .openai_compatible import OpenAICompatibleProvider

__all__ = [
    "AdapterDisabled",
    "Provider",
    "ProviderError",
    "ProviderResponse",
    "MockProvider",
    "OpenAICompatibleProvider",
    "BedrockAdapter",
    "AzureFoundryAdapter",
]