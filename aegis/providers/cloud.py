"""AWS Bedrock and Azure AI Foundry adapters.

Disabled by default. SDKs are imported lazily so the local demo never needs
cloud credentials or packages. Tests exercise the disabled-by-default contract
with mocks; no live cloud integration is claimed.
"""

from __future__ import annotations

import json
import os
from typing import Any

from ..domain import CompletionRequest, ModelRecord
from .base import AdapterDisabled, Provider, ProviderResponse


class BedrockAdapter(Provider):
    name = "aws-bedrock"

    def health(self) -> dict[str, Any]:
        enabled = os.environ.get("AEGIS_ENABLE_BEDROCK", "false").lower() == "true"
        return {
            "provider": self.name,
            "status": "CONFIGURED" if enabled else "DISABLED",
            "note": "Requires explicit enablement and AWS credentials.",
        }

    def complete(self, request: CompletionRequest, model: ModelRecord) -> ProviderResponse:
        if os.environ.get("AEGIS_ENABLE_BEDROCK", "false").lower() != "true":
            raise AdapterDisabled("AWS Bedrock")
        try:
            import boto3  # noqa: PLC0415 - optional dependency, lazy import
        except ImportError as exc:  # pragma: no cover - depends on optional install
            raise AdapterDisabled("AWS Bedrock (boto3 not installed)") from exc
        region = os.environ.get("AWS_REGION", "eu-west-1")
        client = boto3.client("bedrock-runtime", region_name=region)
        body = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": request.max_tokens,
            "messages": request.messages,
        }
        response = client.invoke_model(
            modelId=model.model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(body),
        )
        payload = json.loads(response["body"].read())
        text = "".join(
            part.get("text", "") for part in payload.get("content", []) if part.get("type") == "text"
        )
        return ProviderResponse(
            content=text,
            input_tokens=int(payload.get("usage", {}).get("input_tokens", 0)),
            output_tokens=int(payload.get("usage", {}).get("output_tokens", 0)),
            latency_ms=0.0,
            ttft_ms=0.0,
            simulated=False,
            provider_name="aws-bedrock",
        )


class AzureFoundryAdapter(Provider):
    name = "azure-ai-foundry"

    def health(self) -> dict[str, Any]:
        enabled = os.environ.get("AEGIS_ENABLE_AZURE_FOUNDRY", "false").lower() == "true"
        return {
            "provider": self.name,
            "status": "CONFIGURED" if enabled else "DISABLED",
            "note": "Requires explicit enablement and Azure credentials.",
        }

    def complete(self, request: CompletionRequest, model: ModelRecord) -> ProviderResponse:
        if os.environ.get("AEGIS_ENABLE_AZURE_FOUNDRY", "false").lower() != "true":
            raise AdapterDisabled("Azure AI Foundry")
        endpoint = os.environ.get("AZURE_AI_INFERENCE_ENDPOINT", "")
        if not endpoint:
            raise AdapterDisabled("Azure AI Foundry (endpoint not configured)")
        # Lazy import keeps the default profile dependency-free.
        try:
            from azure.ai.inference import ChatCompletionsClient  # noqa: PLC0415
            from azure.core.credentials import AzureKeyCredential  # noqa: PLC0415
        except ImportError as exc:  # pragma: no cover - optional dependency
            raise AdapterDisabled("Azure AI Foundry (SDK not installed)") from exc
        client = ChatCompletionsClient(
            endpoint=endpoint,
            credential=AzureKeyCredential(os.environ.get("AZURE_AI_INFERENCE_KEY", "")),
        )
        result = client.complete(messages=request.messages, max_tokens=request.max_tokens)
        usage = getattr(result, "usage", None)
        return ProviderResponse(
            content=str(getattr(result, "content", "")),
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            latency_ms=0.0,
            ttft_ms=0.0,
            simulated=False,
            provider_name="azure-ai-foundry",
        )