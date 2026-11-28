"""Runtime configuration. Demo credentials are opt-in and loud about it."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(os.environ.get("AEGIS_ROOT", str(Path(__file__).resolve().parent.parent)))


@dataclass
class ApiKey:
    key: str
    role: str
    tenant: str


@dataclass
class Settings:
    root: Path = field(default_factory=lambda: ROOT)
    host: str = field(default_factory=lambda: os.environ.get("AEGIS_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.environ.get("AEGIS_PORT", "8000")))
    api_keys: dict[str, ApiKey] = field(default_factory=dict)
    demo_keys_active: bool = True
    rate_limit_per_minute: int = field(
        default_factory=lambda: int(os.environ.get("AEGIS_RATE_LIMIT_RPM", "120"))
    )
    max_request_bytes: int = 1_000_000
    cors_origins: list[str] = field(
        default_factory=lambda: [o for o in os.environ.get("AEGIS_CORS_ORIGINS", "").split(",") if o]
    )

    @classmethod
    def load(cls) -> Settings:
        settings = cls()
        raw = os.environ.get("AEGIS_API_KEYS")
        if raw:
            try:
                mapping = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise ValueError("AEGIS_API_KEYS must be a JSON object") from exc
            settings.demo_keys_active = False
        else:
            # Clearly-labelled local demo keys. Never use these outside a lab.
            mapping = {
                "aegis-admin-demo": {"role": "admin", "tenant": "acme-retail"},
                "aegis-operator-demo": {"role": "operator", "tenant": "acme-retail"},
                "aegis-client-demo": {"role": "client", "tenant": "acme-retail"},
                "aegis-health-demo": {"role": "client", "tenant": "health-north"},
                "aegis-sandbox-demo": {"role": "client", "tenant": "sandbox"},
            }
        settings.api_keys = {
            key: ApiKey(key=key, role=str(value["role"]), tenant=str(value["tenant"]))
            for key, value in mapping.items()
        }
        return settings

    @property
    def policies_dir(self) -> Path:
        return self.root / "policies"

    @property
    def evidence_dir(self) -> Path:
        return self.root / "evidence"

    def paths(self) -> dict[str, Path]:
        return {
            "catalog": self.policies_dir / "model_catalog.yaml",
            "classification": self.policies_dir / "data_classification.yaml",
            "tenants": self.policies_dir / "tenants.yaml",
            "routing": self.policies_dir / "routing_rules.yaml",
            "registry_snapshot": self.evidence_dir / "registry_snapshot.json",
            "audit": self.evidence_dir / "audit" / "decisions.jsonl",
            "litellm_config": self.root / "config" / "litellm.generated.yaml",
        }