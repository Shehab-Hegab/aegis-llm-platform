"""Static validation of repository configuration and evidence integrity."""

from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
findings: list[str] = []
failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (findings if condition else failures).append(f"{'PASS' if condition else 'FAIL'} {name} {detail}".strip())


for name in ("model_catalog.yaml", "data_classification.yaml", "tenants.yaml", "routing_rules.yaml"):
    path = ROOT / "policies" / name
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        check(f"yaml:{name}", isinstance(data, dict))
    except Exception as exc:  # noqa: BLE001 - validation script reports all errors
        failures.append(f"FAIL yaml:{name}: {exc}")

config = ROOT / "config" / "litellm.generated.yaml"
check("litellm config generated", config.exists())
if config.exists():
    body = config.read_text(encoding="utf-8")
    parsed = yaml.safe_load(body)
    check("litellm config parses", isinstance(parsed, dict))
    check("litellm has env refs", "os.environ/" in body)
    check("litellm has no literal keys", not re.search(r"sk-[A-Za-z0-9]{20,}", body))

for required in (
    "README.md", "docs/environment_assessment.md", "docs/architecture/system_design.md",
    "docs/implementation_status.md", "docs/interview/honest_project_scope.md",
    "evidence/benchmark_reports", "evidence/test_reports",
):
    check(f"exists:{required}", (ROOT / required).exists())

reports = sorted((ROOT / "evidence" / "benchmark_reports").glob("*.json"))
check("real benchmark reports exist", len(reports) >= 2, f"({len(reports)} found)")
for report in reports:
    data = json.loads(report.read_text(encoding="utf-8"))
    check(f"report has samples:{report.name}", len(data.get("samples", [])) > 0)

secret_pattern = re.compile(r"(sk-[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|BEGIN (RSA |EC )?PRIVATE KEY)")
for path in ROOT.rglob("*"):
    if not path.is_file() or ".git" in path.parts or "__pycache__" in path.parts:
        continue
    if path.suffix in {".pyc", ".png", ".jpg", ".svg", ".jsonl"}:
        continue
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    if secret_pattern.search(text):
        failures.append(f"FAIL possible secret in {path.relative_to(ROOT)}")

out = ROOT / "evidence" / "validation.txt"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(findings + failures) + "\n", encoding="utf-8")
print("\n".join(findings + failures))
print(f"\nvalidation: {len(findings)} passed, {len(failures)} failed -> {out}")
if failures:
    raise SystemExit(1)