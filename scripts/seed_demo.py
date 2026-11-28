"""Generate reproducible synthetic traffic against a running Aegis API.

Never sends real sensitive prompts. Writes evidence/demo_run.json with a
step-by-step record of policy decisions, routing outcomes and fallbacks.
"""

from __future__ import annotations

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
KEYS = {
    "client": "aegis-client-demo",
    "operator": "aegis-operator-demo",
    "health": "aegis-health-demo",
    "sandbox": "aegis-sandbox-demo",
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default=str(ROOT / "evidence" / "demo_run.json"))
    args = parser.parse_args()
    client = httpx.Client(base_url=args.url, timeout=15.0)
    events: list[dict[str, object]] = []

    def record(step: str, response: httpx.Response, expected: str) -> None:
        try:
            body = response.json()
        except ValueError:
            body = {"text": response.text[:200]}
        events.append({
            "step": step,
            "expected": expected,
            "http_status": response.status_code,
            "reason_code": body.get("reason_code") if isinstance(body, dict) else None,
            "selected_model": body.get("model") if isinstance(body, dict) else None,
            "environment": (body.get("aegis") or {}).get("environment") if isinstance(body, dict) else None,
            "fallback_used": (body.get("aegis") or {}).get("fallback_used") if isinstance(body, dict) else None,
            "simulated": (body.get("aegis") or {}).get("simulated") if isinstance(body, dict) else None,
            "passed": (
                response.status_code == 200 if expected == "allow"
                else response.status_code == 422 and bool(body.get("fail_closed"))
            ),
        })

    client.post("/reliability/reset", headers={"X-API-Key": KEYS["operator"]})
    def step(
        name: str, classification: str, key: str, expected: str, **extra: object
    ) -> tuple[str, dict[str, object], str, str]:
        return (
            name,
            {"prompt": f"Synthetic {classification.lower()} prompt", "data_classification": classification, **extra},
            KEYS[key],
            expected,
        )

    steps = [
        step("public-route", "PUBLIC", "client", "allow"),
        step("internal-route", "INTERNAL", "client", "allow"),
        step("confidential-route", "CONFIDENTIAL", "client", "allow"),
        step("restricted-blocked", "RESTRICTED", "client", "deny"),
        step("restricted-enclave", "RESTRICTED", "health", "allow", routing_strategy="explicit"),
    ]
    for name, payload, key, expected in steps:
        record(name, client.post("/v1/chat/completions", json=payload, headers={"X-API-Key": key}), expected)

    client.post(
        "/reliability/inject", json={"model_id": "mock-echo", "mode": "error", "calls": 2},
        headers={"X-API-Key": KEYS["operator"]},
    )
    record(
        "safe-fallback",
        client.post(
            "/v1/chat/completions",
            json={"prompt": "Synthetic fallback prompt", "data_classification": "PUBLIC",
                  "routing_strategy": "lowest_cost"},
            headers={"X-API-Key": KEYS["sandbox"]},
        ),
        "allow",
    )
    client.post("/reliability/reset", headers={"X-API-Key": KEYS["operator"]})

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "url": args.url,
        "note": "All prompts are synthetic. All local providers are simulated.",
        "health": client.get("/health").json(),
        "steps": events,
        "passed": sum(1 for e in events if e["passed"]),
        "total": len(events),
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"demo steps passed: {report['passed']}/{report['total']} -> {out}")
    for event in events:
        print(f"  {event['step']:<22} {event['http_status']} {event['reason_code'] or ''} "
              f"model={event['selected_model']} fallback={event['fallback_used']}")


if __name__ == "__main__":
    main()