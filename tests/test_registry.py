"""Model Garden lifecycle and persistence."""

from __future__ import annotations

from pathlib import Path

import pytest

from aegis.domain import DataClass, Environment, Health
from aegis.registry import ModelRegistry, RegistryError

CATALOG = Path(__file__).resolve().parents[1] / "policies" / "model_catalog.yaml"


def test_registry_loads_seed_with_expected_fields(tmp_path: Path) -> None:
    registry = ModelRegistry(CATALOG, tmp_path / "snapshot.json")
    models = registry.list()
    assert len(models) >= 10
    model = registry.get("onprem-qwen25-3b")
    assert model and model.deployment_environment is Environment.ON_PREMISE
    assert DataClass.CONFIDENTIAL in model.data_classification_allowed
    assert "illustrative" in registry.seed_disclaimer.lower()


def test_approve_disable_persist(tmp_path: Path) -> None:
    path = tmp_path / "snapshot.json"
    registry = ModelRegistry(CATALOG, path)
    registry.approve("aws-bedrock-nova-lite")
    registry.disable("mock-slow")
    reloaded = ModelRegistry(CATALOG, path)
    assert reloaded.get("aws-bedrock-nova-lite").approved is True
    assert reloaded.get("mock-slow").enabled is False


def test_patch_health_and_validation(tmp_path: Path) -> None:
    registry = ModelRegistry(CATALOG, tmp_path / "snapshot.json")
    updated = registry.patch("mock-echo", {"health_status": "DEGRADED", "capability_tier": 2})
    assert updated.health_status is Health.DEGRADED
    assert updated.capability_tier == 2
    with pytest.raises(RegistryError):
        registry.patch("mock-echo", {"approved": True})


def test_cannot_add_unapproved_model(tmp_path: Path) -> None:
    registry = ModelRegistry(CATALOG, tmp_path / "snapshot.json")
    with pytest.raises(RegistryError):
        registry.add({
            "model_id": "new", "display_name": "New", "provider": "mock",
            "deployment_environment": "MOCK", "approved": False,
        })