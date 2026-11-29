"""Execute the interview-readiness checklist against running services.

Checks: gateway request, routing between two models, model failure + fallback,
sensitive-data block, benchmark evidence. Results are written to
evidence/readiness_checks.json. Grafana/Docker/Kubernetes checks are recorded
separately in docs/interview/readiness_matrix.md because they require binaries
that are not guaranteed on the demo host.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]
CLIENT = "aegis-client-demo"
OPERATOR = "aegis-operator-demo"
SANDBOX = "aegis-sandbox-demo"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", default="http://127.0.0.1:8011")
    parser.add_argument("--gateway", default="http://127.0.0.1:4000")
    parser.add_argument("--out", default=str(ROOT / "evidence" / "readiness_checks.json"))
    args = parser.parse_args()
    api = httpx.Client(base_url=args.api, timeout=45.0)
    gateway = httpx.Client(base_url=args.gateway, timeout=45.0)
    results: list[dict[str, Any]] = []

    def record(check: str, passed: bool, detail: str, evidence: Any = None) -> None:
        results.append({"check": check, "passed": passed, "detail": detail, "evidence": evidence})

    # 1. Gateway with a real LiteLLM proxy process.
    try:
        r = gateway.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer aegis-gateway-master"},
            json={
                "model": "onprem-llama31-8b",
                "messages": [{"role": "user", "content": "Readiness gateway check"}],
                "max_tokens": 64,
            },
        )
        body = r.json()
        record(
            "gateway_real_request",
            r.status_code == 200 and body.get("model") == "onprem-llama31-8b",
            f"LiteLLM proxy -> Aegis API -> model {body.get('model')}",
            {"status": r.status_code, "model": body.get("model")},
        )
    except httpx.HTTPError as exc:
        record("gateway_real_request", False, str(exc))

    # 3. Route to two distinct models.
    models_seen: list[str] = []
    for model_id, regions in (
        ("onprem-qwen25-3b", ["eu"]),
        ("onprem-llama31-8b", ["eu"]),
    ):
        r = api.post(
            "/v1/chat/completions",
            headers={"X-API-Key": CLIENT},
            json={
                "prompt": "Readiness routing check",
                "model": model_id,
                "permitted_regions": regions,
                "routing_strategy": "explicit",
            },
        )
        if r.status_code == 200:
            models_seen.append(r.json().get("model", ""))
    record(
        "routing_between_two_models",
        len(set(models_seen)) == 2,
        f"models used: {models_seen}",
        models_seen,
    )

    # 4. Failure of one model -> safe fallback.
    api.post("/reliability/reset", headers={"X-API-Key": OPERATOR})
    api.post(
        "/reliability/inject",
        headers={"X-API-Key": OPERATOR},
        json={"model_id": "mock-echo", "mode": "error", "calls": 2},
    )
    r = api.post(
        "/v1/chat/completions",
        headers={"X-API-Key": SANDBOX},
        json={"prompt": "Readiness failure check", "routing_strategy": "lowest_cost"},
    )
    body = r.json() if r.status_code == 200 else {}
    fallback = (body.get("aegis") or {}).get("fallback_used")
    record(
        "model_failure_test",
        r.status_code == 200 and fallback is True and body.get("model") == "mock-slow",
        f"primary failed, fallback model={body.get('model')}, fallback_used={fallback}",
        {"status": r.status_code, "model": body.get("model"), "fallback_used": fallback},
    )
    api.post("/reliability/reset", headers={"X-API-Key": OPERATOR})

    # 5. Unauthorised sensitive route blocked.
    r = api.post(
        "/v1/chat/completions",
        headers={"X-API-Key": CLIENT},
        json={"prompt": "Readiness residency check", "data_classification": "RESTRICTED"},
    )
    blocked = r.status_code == 422 and r.json().get("fail_closed") is True
    record(
        "sensitive_routing_blocked",
        blocked,
        f"status={r.status_code}, reason={r.json().get('reason_code')}",
        r.json().get("reason_code"),
    )

    # 9. Benchmark evidence present and sane.
    reports = sorted((ROOT / "evidence" / "benchmark_reports").glob("*.json"))
    ok = len(reports) >= 2
    summaries = []
    for path in reports:
        data = json.loads(path.read_text(encoding="utf-8"))
        summary = data.get("summary", {})
        summaries.append(
            {
                "file": path.name,
                "successful": summary.get("successful"),
                "requests": summary.get("requests"),
                "p95_ms": (summary.get("latency_ms") or {}).get("p95"),
            }
        )
        ok = ok and summary.get("successful") == summary.get("requests") == 40
    record("benchmark_evidence", ok, f"{len(reports)} real reports", summaries)

    payload = {
        "timestamp": datetime.now(UTC).isoformat(),
        "api": args.api,
        "gateway": args.gateway,
        "checks": results,
        "passed": sum(1 for r in results if r["passed"]),
        "total": len(results),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"readiness: {payload['passed']}/{payload['total']} -> {out}")
    for item in results:
        print(f"  {'PASS' if item['passed'] else 'FAIL'} {item['check']}: {item['detail']}")


if __name__ == "__main__":
    main()
