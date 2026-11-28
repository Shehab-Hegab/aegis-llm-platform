"""Policy engine: deny by default, classification, residency, tenants."""

from __future__ import annotations

import pytest

from aegis.domain import DataClass
from aegis.policy import PolicyEngine


def test_public_acme_has_eligible_models(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "PUBLIC")
    assert d.allowed and d.reason_code == "POLICY_ALLOWED"
    assert "onprem-llama31-8b" in d.eligible_model_ids
    assert d.policy_version == "1.2.0"
    assert d.decision_timestamp.endswith("Z") or "+" in d.decision_timestamp


def test_confidential_never_reaches_regional_or_hyperscaler(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "CONFIDENTIAL")
    assert d.allowed
    forbidden = {"regional-claude-haiku", "aws-bedrock-nova-lite", "azure-foundry-phi4", "mock-echo"}
    assert forbidden.isdisjoint(d.eligible_model_ids)
    assert d.rejected_candidates
    reasons = {r["reason_code"] for r in d.rejected_candidates}
    assert "CLASSIFICATION_NOT_ALLOWED" in reasons or "ENVIRONMENT_NOT_ALLOWED" in reasons


def test_restricted_denied_for_unauthorised_tenant(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "RESTRICTED")
    assert not d.allowed and d.reason_code == "TENANT_CLASS_DENIED"


def test_restricted_allowed_only_in_enclave(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("health-north", "RESTRICTED")
    assert d.allowed
    assert d.eligible_model_ids == ["onprem-restricted-mistral"]
    assert d.eligible_model_ids[0] != ""


def test_invalid_classification_denies(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "TOP_SECRET")
    assert not d.allowed and d.reason_code == "INVALID_CLASSIFICATION"


def test_unknown_tenant_denies(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("ghost-tenant", "PUBLIC")
    assert not d.allowed and d.reason_code == "UNKNOWN_TENANT"


def test_region_not_permitted_by_tenant(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("sandbox", "PUBLIC", permitted_regions=["eu"])
    assert not d.allowed and d.reason_code == "REGION_DENIED"


def test_unapproved_model_cannot_be_selected(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "PUBLIC", requested_model="unapproved-experimental")
    assert not d.allowed and d.reason_code == "MODEL_NOT_APPROVED"


def test_approved_model_wrong_classification(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("acme-retail", "PUBLIC", requested_model="onprem-restricted-mistral")
    assert not d.allowed
    assert d.reason_code == "NO_ELIGIBLE_MODEL"
    assert d.rejected_candidates[0]["reason_code"] == "CLASSIFICATION_NOT_ALLOWED"


def test_capability_and_task_are_hard_constraints(policy: PolicyEngine) -> None:
    assert policy.evaluate_request("acme-retail", "PUBLIC", required_capability=5).allowed is False
    assert policy.evaluate_request("sandbox", "PUBLIC", requested_task="translation").allowed is False


def test_client_cannot_inject_allowed_classification(policy: PolicyEngine) -> None:
    # A client may not escalate by naming a model/environment directly.
    d = policy.evaluate_request(
        "sandbox", "PUBLIC", requested_model="onprem-restricted-mistral",
        request_metadata={"deployment_environment": "ON_PREMISE", "approved": True},
    )
    assert not d.allowed


def test_tenant_model_allowlist_enforced(policy: PolicyEngine) -> None:
    d = policy.evaluate_request("sandbox", "PUBLIC", requested_model="onprem-llama31-8b")
    assert not d.allowed and d.reason_code == "NO_ELIGIBLE_MODEL"
    assert d.rejected_candidates[0]["reason_code"] == "TENANT_MODEL_DENIED"


@pytest.mark.parametrize("classification", [c.value for c in DataClass])
def test_all_classes_return_structured_decision(policy: PolicyEngine, classification: str) -> None:
    d = policy.evaluate_request("health-north", classification)
    assert isinstance(d.allowed, bool)
    assert d.reason_code
    assert d.explanation
    assert isinstance(d.rejected_candidates, list)