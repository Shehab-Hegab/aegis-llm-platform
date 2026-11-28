"""Shared fixtures using the checked-in policy files and isolated snapshots."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aegis.policy import PolicyEngine
from aegis.registry import ModelRegistry
from aegis.routing import RoutingEngine

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT / "policies"

# Test modules import aegis.api.app at collection time, which builds a module-level
# app and loads the snapshot. Delete stale runtime state BEFORE that import,
# otherwise a previous failing run can poison this run.
SNAPSHOT = ROOT / "evidence" / "registry_snapshot.json"
if SNAPSHOT.exists():
    SNAPSHOT.unlink()


@pytest.fixture
def registry(tmp_path: Path) -> ModelRegistry:
    return ModelRegistry(POLICIES / "model_catalog.yaml", tmp_path / "snapshot.json")


@pytest.fixture
def policy(registry: ModelRegistry) -> PolicyEngine:
    return PolicyEngine(POLICIES / "data_classification.yaml", POLICIES / "tenants.yaml", registry)


@pytest.fixture
def routing(registry: ModelRegistry) -> RoutingEngine:
    return RoutingEngine(POLICIES / "routing_rules.yaml", registry)


@pytest.fixture(scope="session", autouse=True)
def clean_snapshot() -> None:
    """Tests always start from the checked-in seed catalog, not stale state."""
    snapshot = ROOT / "evidence" / "registry_snapshot.json"
    if snapshot.exists():
        snapshot.unlink()


@pytest.fixture
def client() -> TestClient:
    from aegis.api.app import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def keys() -> dict[str, str]:
    return {
        "admin": "aegis-admin-demo",
        "operator": "aegis-operator-demo",
        "client": "aegis-client-demo",
        "health": "aegis-health-demo",
        "sandbox": "aegis-sandbox-demo",
    }