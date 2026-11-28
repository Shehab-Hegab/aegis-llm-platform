"""HTTP API end-to-end tests using the real application."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_is_public(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "UP"
    assert r.json()["policy_version"] == "1.2.0"


def test_models_require_key(client: TestClient) -> None:
    assert client.get("/models").status_code == 401
    assert client.get("/models", headers={"X-API-Key": "bogus"}).status_code == 401
    r = client.get("/models", headers={"X-API-Key": "aegis-client-demo"})
    assert r.status_code == 200
    assert r.json()["count"] >= 10


def test_rbac_admin_only(client: TestClient) -> None:
    assert client.post("/models/mock-echo/disable", headers={"X-API-Key": "aegis-client-demo"}).status_code == 403
    assert client.post("/models/mock-echo/disable", headers={"X-API-Key": "aegis-admin-demo"}).status_code == 200
    assert client.post("/models/mock-echo/approve", headers={"X-API-Key": "aegis-admin-demo"}).status_code == 200
    # restore enabled state so later tests observe the seed catalog
    assert client.post("/models/mock-echo/enable", headers={"X-API-Key": "aegis-admin-demo"}).status_code == 200


def test_public_chat_completes(client: TestClient) -> None:
    r = client.post(
        "/v1/chat/completions",
        headers={"X-API-Key": "aegis-client-demo"},
        json={"prompt": "Say hello", "data_classification": "PUBLIC"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["choices"][0]["message"]["content"].startswith("[SIMULATED")
    assert body["aegis"]["simulated"] is True
    assert body["aegis"]["policy"]["allowed"] is True
    assert body["aegis"]["environment"] in {"ON_PREMISE", "PRIVATE_CLOUD"}


def test_restricted_request_is_blocked(client: TestClient) -> None:
    r = client.post(
        "/v1/chat/completions",
        headers={"X-API-Key": "aegis-client-demo"},
        json={"prompt": "restricted content", "data_classification": "RESTRICTED"},
    )
    assert r.status_code == 422
    assert r.json()["fail_closed"] is True
    assert r.json()["reason_code"] == "TENANT_CLASS_DENIED"


def test_restricted_request_from_authorised_tenant(client: TestClient) -> None:
    r = client.post(
        "/v1/chat/completions",
        headers={"X-API-Key": "aegis-health-demo"},
        json={"prompt": "restricted content", "data_classification": "RESTRICTED", "routing_strategy": "explicit"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["model"] == "onprem-restricted-mistral"


def test_failure_injection_and_fallback(client: TestClient) -> None:
    client.post("/reliability/reset", headers={"X-API-Key": "aegis-operator-demo"})
    client.post(
        "/reliability/inject",
        headers={"X-API-Key": "aegis-operator-demo"},
        json={"model_id": "mock-echo", "mode": "error", "calls": 2},
    )
    r = client.post(
        "/v1/chat/completions",
        headers={"X-API-Key": "aegis-sandbox-demo"},
        json={"prompt": "fallback demo", "data_classification": "PUBLIC", "routing_strategy": "lowest_cost"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["aegis"]["fallback_used"] is True
    assert r.json()["model"] == "mock-slow"
    client.post("/reliability/reset", headers={"X-API-Key": "aegis-operator-demo"})


def test_operator_role_required_for_injection(client: TestClient) -> None:
    r = client.post(
        "/reliability/inject",
        headers={"X-API-Key": "aegis-client-demo"},
        json={"model_id": "mock-echo", "mode": "error"},
    )
    assert r.status_code == 403


def test_metrics_expose_real_samples(client: TestClient) -> None:
    client.get("/health")
    r = client.get("/metrics")
    assert r.status_code == 200
    assert "aegis_requests_total" in r.text
    assert "aegis_policy_decisions_total" in r.text


def test_ui_is_served(client: TestClient) -> None:
    r = client.get("/")
    assert r.status_code == 200 and "AEGIS" in r.text
    assert client.get("/ui/app.js").status_code == 200
    assert client.get("/ui/style.css").status_code == 200


def test_gpu_estimate_endpoint(client: TestClient) -> None:
    r = client.get(
        "/gpu/estimate",
        headers={"X-API-Key": "aegis-client-demo"},
        params={"params_billions": 3, "gpu_vram_gb": 4, "context_length": 8192, "concurrency": 4},
    )
    assert r.status_code == 200
    assert r.json()["fits"] is False


def test_litellm_config_endpoint(client: TestClient) -> None:
    r = client.get("/config/litellm", headers={"X-API-Key": "aegis-operator-demo"})
    assert r.status_code == 200
    assert len(r.json()["model_list"]) >= 7