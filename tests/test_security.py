"""Security controls: no raw prompts in logs, no secrets in generated config."""

from __future__ import annotations

import hashlib
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from aegis.audit import AuditLog, prompt_fingerprint
from aegis.gateway_config import build_config
from aegis.registry import ModelRegistry

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ROOT / "policies"


def test_prompt_fingerprint_is_stable_and_hashed() -> None:
    digest, length = prompt_fingerprint("super secret prompt")
    assert digest == hashlib.sha256(b"super secret prompt").hexdigest()[:16]
    assert length == len("super secret prompt")
    assert "super secret" not in digest


def test_audit_never_persists_raw_prompt(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    log.append(
        "inference_completed",
        tenant_id="t", prompt="TOP SECRET PROMPT CONTENT", messages=[{"role": "user", "content": "x"}],
        api_key="sk-should-not-appear", prompt_sha256="abc", prompt_length=21,
    )
    raw = (tmp_path / "audit.jsonl").read_text(encoding="utf-8")
    assert "TOP SECRET" not in raw and "sk-should-not-appear" not in raw and "messages" not in raw
    assert '"prompt_sha256": "abc"' in raw


def test_raw_prompt_absent_after_live_request(client: TestClient) -> None:
    marker = "UNIQUE_SENSITIVE_MARKER_928374"
    r = client.post(
        "/v1/chat/completions",
        headers={"X-API-Key": "aegis-client-demo"},
        json={"prompt": marker, "data_classification": "PUBLIC"},
    )
    assert r.status_code == 200
    audit_path = ROOT / "evidence" / "audit" / "decisions.jsonl"
    raw = audit_path.read_text(encoding="utf-8")
    assert marker not in raw
    assert hashlib.sha256(marker.encode()).hexdigest()[:16] in raw


def test_generated_litellm_config_has_no_credentials() -> None:
    registry = ModelRegistry(POLICIES / "model_catalog.yaml", None)
    config = build_config(registry)
    text = yaml.safe_dump(config)
    assert "os.environ/" in text
    assert "sk-" not in text
    assert config["litellm_settings"]["callbacks"] == ["prometheus"]
    assert config["litellm_settings"]["cache"] is False  # no Redis in local profile
    for entry in config["model_list"]:
        assert entry["model_info"]["tier"] in {"free", "paid"}
    assert config["router_settings"]["enable_tag_filtering"] is True


def test_no_secret_files_are_tracked() -> None:
    for path in ROOT.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        if path.suffix in {".pem", ".key", ".p12", ".pfx"}:
            raise AssertionError(f"private key material present: {path}")
    env_example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "AEGIS_API_KEYS" in env_example