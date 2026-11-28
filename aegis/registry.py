"""Model Garden: version-controlled seed catalog plus JSON persistence."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

import yaml

from .domain import Health, ModelRecord, utc_now


class RegistryError(ValueError):
    """Raised for invalid registry mutations."""


class ModelRegistry:
    """In-memory registry backed by a JSON snapshot and a YAML seed catalog.

    The YAML catalog is the source of truth for the default demo deployment set.
    Runtime admin changes (approve/disable/create/patch/health) are persisted to
    a JSON snapshot so they survive process restarts without a database.
    """

    def __init__(self, catalog_path: Path, snapshot_path: Path | None = None) -> None:
        self.catalog_path = Path(catalog_path)
        self.snapshot_path = Path(snapshot_path) if snapshot_path else None
        self._models: dict[str, ModelRecord] = {}
        self.seed_disclaimer: str = ""
        self._load_seed()
        if self.snapshot_path and self.snapshot_path.exists():
            self._load_snapshot()
        else:
            self._persist()

    def _load_seed(self) -> None:
        raw = yaml.safe_load(self.catalog_path.read_text(encoding="utf-8"))
        self.seed_disclaimer = str(raw.get("cost_disclaimer", ""))
        for entry in raw.get("models", []):
            model = ModelRecord.from_dict(entry)
            self._models[model.model_id] = model

    def _load_snapshot(self) -> None:
        data = json.loads(self.snapshot_path.read_text(encoding="utf-8"))  # type: ignore[union-attr]
        for model_id, payload in data.get("models", {}).items():
            self._models[model_id] = ModelRecord.from_dict(payload)

    def _persist(self) -> None:
        if not self.snapshot_path:
            return
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": utc_now(),
            "models": {mid: m.to_dict() for mid, m in self._models.items()},
        }
        self.snapshot_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def list(self, *, approved_only: bool = False, enabled_only: bool = False) -> list[ModelRecord]:
        models = list(self._models.values())
        if approved_only:
            models = [m for m in models if m.approved]
        if enabled_only:
            models = [m for m in models if m.enabled]
        return sorted(models, key=lambda m: m.model_id)

    def get(self, model_id: str) -> ModelRecord | None:
        return self._models.get(model_id)

    INT_FIELDS = {"maximum_context_length", "capability_tier", "maximum_concurrency"}
    FLOAT_FIELDS = {
        "estimated_input_cost_per_1k_tokens",
        "estimated_output_cost_per_1k_tokens",
        "gpu_memory_requirement_gb",
        "base_latency_ms",
    }
    BOOL_FIELDS = {"enabled", "approved", "fallback_eligible", "simulated"}
    LIST_FIELDS = {
        "supported_tasks", "input_modalities", "output_modalities",
        "data_classification_allowed", "permitted_regions",
    }
    DICT_FIELDS = {"residency_constraints"}

    @classmethod
    def _parse(cls, payload: dict[str, Any]) -> ModelRecord:
        """Convert untrusted admin input into a validated, typed domain record.

        Without this, a wrong type (e.g. `capability_tier: "abc"`) is stored as-is,
        then breaks comparisons in policy/routing or returns HTTP 500 later.
        """
        cleaned = dict(payload)
        try:
            for field in cls.INT_FIELDS & cleaned.keys():
                value = cleaned[field]
                if isinstance(value, bool) or (isinstance(value, float) and not value.is_integer()):
                    raise ValueError(f"{field} must be an integer")
                int_value = int(value)
                if int_value < 1:
                    raise ValueError(f"{field} must be at least 1")
                cleaned[field] = int_value
            for field in cls.FLOAT_FIELDS & cleaned.keys():
                value = cleaned[field]
                if isinstance(value, bool):
                    raise ValueError(f"{field} must be a number")
                float_value = float(value)
                if not math.isfinite(float_value) or float_value < 0:
                    raise ValueError(f"{field} must be finite and non-negative")
                cleaned[field] = float_value
            for field in cls.BOOL_FIELDS & cleaned.keys():
                value = cleaned[field]
                if isinstance(value, bool):
                    continue
                if str(value).lower() in {"true", "1", "yes"}:
                    cleaned[field] = True
                elif str(value).lower() in {"false", "0", "no"}:
                    cleaned[field] = False
                else:
                    raise ValueError(f"{field} must be a boolean")
            for field in cls.LIST_FIELDS & cleaned.keys():
                value = cleaned[field]
                if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
                    raise ValueError(f"{field} must be a list of strings")
            for field in cls.DICT_FIELDS & cleaned.keys():
                if not isinstance(cleaned[field], dict):
                    raise ValueError(f"{field} must be an object")
            return ModelRecord.from_dict(cleaned)
        except (ValueError, TypeError, KeyError) as exc:
            raise RegistryError(f"invalid model record: {exc}") from exc

    def add(self, payload: dict[str, Any]) -> ModelRecord:
        model = self._parse(payload)
        if not model.model_id or model.model_id in self._models:
            raise RegistryError(f"model_id missing or already exists: {model.model_id!r}")
        if not model.approved:
            raise RegistryError("new models must be explicitly approved before use")
        model.created_at = model.updated_at = utc_now()
        self._models[model.model_id] = model
        self._persist()
        return model

    def patch(self, model_id: str, changes: dict[str, Any]) -> ModelRecord:
        model = self.get(model_id)
        if model is None:
            raise RegistryError(f"unknown model_id: {model_id}")
        allowed = {
            "display_name", "provider", "endpoint_reference", "supported_tasks",
            "maximum_context_length", "data_classification_allowed", "permitted_regions",
            "residency_constraints", "estimated_input_cost_per_1k_tokens",
            "estimated_output_cost_per_1k_tokens", "latency_tier", "capability_tier",
            "quantization", "gpu_memory_requirement_gb", "maximum_concurrency",
            "health_status", "fallback_eligible", "base_latency_ms", "simulated",
        }
        unknown = set(changes) - allowed
        if unknown:
            raise RegistryError(f"unsupported patch fields: {sorted(unknown)}")
        current = model.to_dict()
        current.update(changes)
        current["updated_at"] = utc_now()
        updated = self._parse(current)
        self._models[model_id] = updated
        self._persist()
        return updated

    def approve(self, model_id: str) -> ModelRecord:
        if model_id not in self._models:
            raise RegistryError(f"unknown model_id: {model_id}")
        model = self._models[model_id]
        model.approved = True
        model.updated_at = utc_now()
        self._persist()
        return model

    def disable(self, model_id: str) -> ModelRecord:
        if model_id not in self._models:
            raise RegistryError(f"unknown model_id: {model_id}")
        model = self._models[model_id]
        model.enabled = False
        model.updated_at = utc_now()
        self._persist()
        return model

    def enable(self, model_id: str) -> ModelRecord:
        if model_id not in self._models:
            raise RegistryError(f"unknown model_id: {model_id}")
        model = self._models[model_id]
        model.enabled = True
        model.updated_at = utc_now()
        self._persist()
        return model

    def set_health(self, model_id: str, status: Health) -> ModelRecord:
        if model_id not in self._models:
            raise RegistryError(f"unknown model_id: {model_id}")
        model = self._models[model_id]
        model.health_status = status
        model.updated_at = utc_now()
        self._persist()
        return model

    def snapshot(self) -> dict[str, Any]:
        return {
            "model_count": len(self._models),
            "approved_count": sum(1 for m in self._models.values() if m.approved),
            "simulated_count": sum(1 for m in self._models.values() if m.simulated),
            "models": [copy.deepcopy(m.to_dict()) for m in self.list()],
            "cost_disclaimer": self.seed_disclaimer,
        }