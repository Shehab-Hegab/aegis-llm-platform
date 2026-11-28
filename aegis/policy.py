"""Data classification, residency and tenant policy evaluation.

Design rules (enforced in code, not only documented):
  * deny by default;
  * explicit allowlists only;
  * a client-supplied model name can never bypass approval/classification;
  * no silent downgrade of data classification;
  * decisions are versioned and timestamped, and never contain raw prompts.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from .domain import DataClass, Environment, ModelRecord, PolicyDecision, utc_now
from .registry import ModelRegistry


def _as_bool(value: Any) -> bool:
    return value is True or str(value).lower() in {"true", "yes", "1"}


class PolicyEngine:
    def __init__(self, policy_path: Path, tenants_path: Path, registry: ModelRegistry) -> None:
        self.policy_path = Path(policy_path)
        self.tenants_path = Path(tenants_path)
        self.registry = registry
        policy_raw = yaml.safe_load(self.policy_path.read_text(encoding="utf-8"))
        tenants_raw = yaml.safe_load(self.tenants_path.read_text(encoding="utf-8"))
        self.version: str = str(policy_raw.get("policy_version", "unknown"))
        self.classes: dict[str, dict[str, Any]] = policy_raw.get("classes", {})
        self.tenants: dict[str, dict[str, Any]] = tenants_raw.get("tenants", {})

    @staticmethod
    def _deny(reason: str, explanation: str, **kwargs: Any) -> PolicyDecision:
        return PolicyDecision(
            allowed=False,
            reason_code=reason,
            explanation=explanation,
            decision_timestamp=utc_now(),
            **kwargs,
        )

    def evaluate_request(
        self,
        tenant_id: str,
        data_classification: str,
        requested_task: str = "chat",
        required_capability: int = 1,
        permitted_regions: list[str] | None = None,
        requested_model: str | None = None,
        request_metadata: dict[str, Any] | None = None,
    ) -> PolicyDecision:
        metadata = request_metadata or {}
        common: dict[str, Any] = {
            "tenant_id": tenant_id,
            "data_classification": data_classification,
            "requested_task": requested_task,
            "requested_model": requested_model,
            "permitted_regions": list(permitted_regions or []),
            "policy_version": self.version,
        }

        try:
            classification = DataClass(str(data_classification).upper())
        except ValueError:
            return self._deny(
                "INVALID_CLASSIFICATION",
                "Unknown data classification; requests must declare a supported class.",
                **common,
            )

        tenant = self.tenants.get(tenant_id)
        if tenant is None:
            return self._deny("UNKNOWN_TENANT", "Tenant is not registered.", **common)

        tenant_classes = set(tenant.get("allowed_data_classes", []))
        if classification.value not in tenant_classes:
            return self._deny(
                "TENANT_CLASS_DENIED",
                f"Tenant {tenant_id!r} is not authorized for {classification.value} data.",
                **common,
            )

        tenant_regions = set(tenant.get("allowed_regions", []))
        requested_regions = list(permitted_regions or [])
        if not requested_regions:
            requested_regions = sorted(tenant_regions)
        unauthorized_regions = [r for r in requested_regions if r not in tenant_regions]
        if unauthorized_regions:
            return self._deny(
                "REGION_DENIED",
                f"Tenant is not authorized for region(s): {', '.join(unauthorized_regions)}.",
                **common,
            )

        class_rule = self.classes.get(classification.value, {})
        allowed_envs = {Environment(e) for e in class_rule.get("allowed_environments", [])}

        explicit_model = None
        if requested_model is not None:
            explicit_model = self.registry.get(requested_model)
            if explicit_model is None:
                return self._deny(
                    "MODEL_NOT_FOUND",
                    "Requested model is not present in the Model Garden.",
                    **common,
                )
            if not explicit_model.approved:
                return self._deny(
                    "MODEL_NOT_APPROVED",
                    "Requested model is not approved for use.",
                    **common,
                )

        candidates: list[ModelRecord] = [explicit_model] if explicit_model else self.registry.list()
        eligible: list[ModelRecord] = []
        rejected: list[dict[str, str]] = []

        tenant_models = tenant.get("allowed_models", ["*"])

        for model in candidates:
            reason = self._rejection_reason(
                model=model,
                classification=classification,
                task=requested_task,
                capability=required_capability,
                regions=requested_regions,
                allowed_envs=allowed_envs,
                class_rule=class_rule,
                tenant_models=tenant_models,
                metadata=metadata,
            )
            if reason is None:
                eligible.append(model)
            else:
                rejected.append({"model_id": model.model_id, "reason_code": reason})

        if not eligible:
            return PolicyDecision(
                allowed=False,
                reason_code="NO_ELIGIBLE_MODEL",
                explanation=(
                    f"No approved, healthy model satisfies {classification.value} policy, "
                    f"task {requested_task!r}, capability {required_capability}, "
                    f"region(s) {requested_regions}."
                ),
                rejected_candidates=rejected,
                decision_timestamp=utc_now(),
                **common,
            )

        selected = eligible[0] if explicit_model else None
        return PolicyDecision(
            allowed=True,
            reason_code="POLICY_ALLOWED",
            explanation=(
                f"{len(eligible)} model(s) eligible for {classification.value} data "
                f"within region(s) {', '.join(requested_regions)}."
                + (f" Explicit model {selected.model_id} approved." if selected else "")
            ),
            eligible_model_ids=[m.model_id for m in eligible],
            selected_model=selected.model_id if selected else None,
            selected_environment=selected.deployment_environment.value if selected else None,
            rejected_candidates=rejected,
            decision_timestamp=utc_now(),
            **common,
        )

    @staticmethod
    def _rejection_reason(
        model: ModelRecord,
        classification: DataClass,
        task: str,
        capability: int,
        regions: list[str],
        allowed_envs: set[Environment],
        class_rule: dict[str, Any],
        tenant_models: list[str],
        metadata: dict[str, Any],
    ) -> str | None:
        if not model.enabled:
            return "MODEL_DISABLED"
        if not model.approved:
            return "MODEL_NOT_APPROVED"
        if model.health_status.value != "HEALTHY":
            return "MODEL_UNHEALTHY"
        if classification not in model.data_classification_allowed:
            return "CLASSIFICATION_NOT_ALLOWED"
        if model.deployment_environment not in allowed_envs:
            return "ENVIRONMENT_NOT_ALLOWED"
        if not set(regions).issubset(set(model.permitted_regions)):
            return "REGION_NOT_ALLOWED"
        if task not in model.supported_tasks:
            return "TASK_NOT_SUPPORTED"
        if model.capability_tier < capability:
            return "CAPABILITY_INSUFFICIENT"
        if metadata.get("requires_streaming") and "stream" not in model.output_modalities:
            return "STREAMING_NOT_SUPPORTED"
        if tenant_models != ["*"] and model.model_id not in tenant_models:
            return "TENANT_MODEL_DENIED"
        if _as_bool(class_rule.get("explicitly_approved_only", False)):
            if not _as_bool(model.residency_constraints.get("restricted_approved", False)):
                return "RESTRICTED_NOT_APPROVED"
        for key, expected in (class_rule.get("required_residency_tags") or {}).items():
            if model.residency_constraints.get(key) != expected:
                return "RESIDENCY_TAG_MISMATCH"
        return None