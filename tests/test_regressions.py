"""Regression tests for defects found during the expert QA pass.

Every test here fails on the pre-fix code and passes after the fixes.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from aegis.api.app import Platform
from aegis.config import ApiKey, Settings
from aegis.metrics import Metrics
from aegis.providers import AzureFoundryAdapter, BedrockAdapter, OpenAICompatibleProvider

ADMIN = {"X-API-Key": "aegis-admin-demo"}
OPERATOR = {"X-API-Key": "aegis-operator-demo"}
CLIENT = {"X-API-Key": "aegis-client-demo"}


def test_invalid_enum_in_patch_returns_400_not_500(client: TestClient) -> None:
    response = client.patch("/models/mock-echo", headers=ADMIN, json={"health_status": "BOGUS"})
    assert response.status_code == 400
    assert "health_status" in response.text or "BOGUS" in response.text


def test_invalid_enum_in_create_returns_400_not_500(client: TestClient) -> None:
    response = client.post(
        "/models",
        headers=ADMIN,
        json={
            "model": {
                "model_id": "bad-model",
                "display_name": "Bad",
                "provider": "mock",
                "deployment_environment": "MOCK",
                "data_classification_allowed": ["NOT_A_CLASS"],
            }
        },
    )
    assert response.status_code == 400


def test_unknown_environment_rejected_cleanly(client: TestClient) -> None:
    response = client.post(
        "/models",
        headers=ADMIN,
        json={
            "model": {
                "model_id": "new-env-model",
                "display_name": "New env",
                "provider": "mock",
                "deployment_environment": "NEW_ENV",
                "approved": True,
            }
        },
    )
    assert response.status_code == 400


def test_duplicate_model_is_400(client: TestClient) -> None:
    response = client.post(
        "/models",
        headers=ADMIN,
        json={
            "model": {
                "model_id": "mock-echo",
                "display_name": "Dup",
                "provider": "mock",
                "deployment_environment": "MOCK",
            }
        },
    )
    assert response.status_code == 400


def test_negative_audit_limit_is_clamped(client: TestClient) -> None:
    response = client.get("/audit/events?limit=-5", headers=OPERATOR)
    assert response.status_code == 200
    body = response.json()
    assert 1 <= body["count"] <= 500
    assert len(body["events"]) == body["count"]


def test_benchmark_endpoint_exposes_summaries(client: TestClient) -> None:
    body = client.get("/benchmarks", headers=CLIENT).json()
    assert body["count"] >= 2
    for report in body["reports"]:
        assert "summary" in report, report
        assert "latency_ms" in report["summary"], report
        assert isinstance(report["summary"]["successful"], int)


def test_body_tenant_cannot_override_api_key_tenant(client: TestClient) -> None:
    response = client.post(
        "/policy/evaluate",
        headers=CLIENT,
        json={"tenant_id": "health-north", "data_classification": "RESTRICTED"},
    )
    assert response.status_code == 200
    assert response.json()["tenant_id"] == "acme-retail"
    assert response.json()["reason_code"] == "TENANT_CLASS_DENIED"


def test_invalid_routing_strategy_is_422(client: TestClient) -> None:
    response = client.post(
        "/v1/chat/completions",
        headers=CLIENT,
        json={"prompt": "hello", "routing_strategy": "magic"},
    )
    assert response.status_code == 422


def test_empty_prompt_is_rejected(client: TestClient) -> None:
    response = client.post("/v1/chat/completions", headers=CLIENT, json={"prompt": "   "})
    # Pydantic request validation is 422 by FastAPI convention.
    assert response.status_code in (400, 422)


def test_health_of_unknown_model_is_404(client: TestClient) -> None:
    assert client.get("/models/does-not-exist/health", headers=CLIENT).status_code == 404


def test_rate_limit_metric_labels_use_tenant_not_key() -> None:
    settings = Settings()
    settings.rate_limit_per_minute = 1
    platform = Platform(settings)
    key = ApiKey(key="secret-key-value", role="client", tenant="acme-retail")
    platform.check_rate_limit(key)
    with pytest.raises(HTTPException):
        platform.check_rate_limit(key)
    value = platform.metrics.sample("aegis_rate_limit_rejections_total", {"tenant": "acme-retail"})
    assert value == 1


def test_disabled_cloud_adapters_report_honest_health(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AEGIS_ENABLE_BEDROCK", raising=False)
    monkeypatch.delenv("AEGIS_ENABLE_AZURE_FOUNDRY", raising=False)
    monkeypatch.delenv("AEGIS_ENABLE_REAL_ENDPOINTS", raising=False)
    assert BedrockAdapter().health()["status"] == "DISABLED"
    assert AzureFoundryAdapter().health()["status"] == "DISABLED"
    assert OpenAICompatibleProvider().health()["status"] == "DISABLED"


def test_metrics_render_is_valid() -> None:
    metrics = Metrics()
    metrics.inc("aegis_requests_total", {"model_id": "m", "environment": "MOCK", "outcome": "success"})
    text = metrics.render().decode()
    assert "aegis_requests_total" in text
    assert "# TYPE aegis_requests_total counter" in text


def test_demo_evidence_is_sane() -> None:
    path = Path(__file__).resolve().parents[1] / "evidence" / "demo_run.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["passed"] == data["total"] == 6
    assert all(step["passed"] for step in data["steps"])
