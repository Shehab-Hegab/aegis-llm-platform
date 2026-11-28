"""Second-pass hardening tests for untrusted admin input and adapter hygiene."""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from aegis.gateway_config import build_config
from aegis.registry import ModelRegistry

ADMIN = {"X-API-Key": "aegis-admin-demo"}
POLICIES = Path(__file__).resolve().parents[1] / "policies"


def test_numeric_string_capability_is_coerced(client: TestClient) -> None:
    response = client.patch("/models/mock-echo", headers=ADMIN, json={"capability_tier": "3"})
    assert response.status_code == 200
    assert response.json()["capability_tier"] == 3
    client.patch("/models/mock-echo", headers=ADMIN, json={"capability_tier": 1})


def test_non_numeric_capability_is_400(client: TestClient) -> None:
    response = client.patch("/models/mock-echo", headers=ADMIN, json={"capability_tier": "abc"})
    assert response.status_code == 400


def test_non_numeric_cost_is_400(client: TestClient) -> None:
    response = client.patch(
        "/models/mock-echo",
        headers=ADMIN,
        json={"estimated_input_cost_per_1k_tokens": "expensive"},
    )
    assert response.status_code == 400


def test_string_instead_of_region_list_is_400(client: TestClient) -> None:
    response = client.patch("/models/mock-echo", headers=ADMIN, json={"permitted_regions": "eu"})
    assert response.status_code == 400


def test_invalid_bool_is_400(client: TestClient) -> None:
    response = client.patch("/models/mock-echo", headers=ADMIN, json={"fallback_eligible": "maybe"})
    assert response.status_code == 400


def test_negative_numeric_values_are_400(client: TestClient) -> None:
    for field, value in (
        ("capability_tier", 0),
        ("base_latency_ms", -5),
        ("estimated_output_cost_per_1k_tokens", -1),
    ):
        response = client.patch("/models/mock-echo", headers=ADMIN, json={field: value})
        assert response.status_code == 400, (field, response.text)


def test_negative_failure_injection_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/reliability/inject",
        headers={"X-API-Key": "aegis-operator-demo"},
        json={"model_id": "mock-echo", "mode": "error", "calls": -5},
    )
    assert response.status_code == 422


def test_generated_env_names_are_shell_safe() -> None:
    registry = ModelRegistry(POLICIES / "model_catalog.yaml", None)
    registry.add({
        "model_id": "weird/model.name",
        "display_name": "Weird",
        "provider": "mock",
        "deployment_environment": "MOCK",
        "approved": True,
    })
    config = build_config(registry)
    for entry in config["model_list"]:
        ref = entry["litellm_params"]["api_key"]
        name = ref.removeprefix("os.environ/")
        assert name.replace("_", "").isalnum(), name
    assert yaml.safe_dump(config)
