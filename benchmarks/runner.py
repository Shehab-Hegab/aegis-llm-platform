"""Reproducible load generator for the Aegis control plane.

Measures real HTTP latency against a running API. All inference in the default
profile is SIMULATED — the orchestration cost and latency are real measurements,
but token generation is deterministic mock behaviour. Reports say so explicitly.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import platform
import statistics
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[1]


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lo, hi = int(index), min(int(index) + 1, len(ordered) - 1)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (index - lo)


def system_metadata() -> dict[str, Any]:
    gpu = "not detected"
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "Command",
             "(Get-CimInstance Win32_VideoController | Where-Object Name -match 'NVIDIA').Name -join '; '"],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if result.stdout.strip():
            gpu = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    commit = ""
    try:
        result = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True,
                                text=True, timeout=5, check=False)
        commit = result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "cpu_logical_cores": platform.processor() or "unknown",
        "gpu": gpu,
        "git_commit": commit,
        "profile": "LOCAL_MOCK — inference is simulated; HTTP + orchestration timings are real",
    }


async def run(args: argparse.Namespace) -> dict[str, Any]:
    dataset = json.loads((ROOT / "benchmarks" / "datasets" / "prompts.json").read_text(encoding="utf-8"))
    prompts = dataset["short"] + dataset["long"]
    semaphore = asyncio.Semaphore(args.concurrency)
    results: list[dict[str, Any]] = []
    client = httpx.AsyncClient(base_url=args.url, timeout=args.timeout, headers={"X-API-Key": args.api_key})

    async def one(index: int) -> None:
        async with semaphore:
            body = {
                "prompt": prompts[index % len(prompts)],
                "data_classification": args.classification,
                "routing_strategy": args.strategy,
                "task": "chat",
            }
            started = time.perf_counter()
            try:
                response = await client.post("/v1/chat/completions", json=body)
                latency = (time.perf_counter() - started) * 1000.0
                is_json = response.headers.get("content-type", "").startswith("application/json")
                payload = response.json() if is_json else {}
                aegis = payload.get("aegis", {})
                usage = payload.get("usage", {})
                results.append({
                    "index": index, "status": response.status_code, "latency_ms": round(latency, 3),
                    "model": payload.get("model", ""), "environment": aegis.get("environment", ""),
                    "simulated": aegis.get("simulated", True),
                    "fallback_used": aegis.get("fallback_used", False),
                    "reason_code": payload.get("reason_code", ""),
                    "input_tokens": usage.get("prompt_tokens", 0),
                    "output_tokens": usage.get("completion_tokens", 0),
                })
            except httpx.HTTPError as exc:
                latency = (time.perf_counter() - started) * 1000.0
                results.append({
                    "index": index, "status": 0, "latency_ms": round(latency, 3),
                    "error": str(exc)[:200], "model": "", "environment": "", "simulated": True,
                    "fallback_used": False, "reason_code": "HTTP_ERROR",
                    "input_tokens": 0, "output_tokens": 0,
                })

    started = time.perf_counter()
    await asyncio.gather(*(one(i) for i in range(args.requests)))
    wall_s = max(time.perf_counter() - started, 1e-9)

    latencies = [r["latency_ms"] for r in results]
    successes = [r for r in results if r["status"] == 200]
    input_tokens = sum(r["input_tokens"] for r in results)
    output_tokens = sum(r["output_tokens"] for r in results)
    models: dict[str, int] = {}
    for r in successes:
        models[r["model"]] = models.get(r["model"], 0) + 1
    report = {
        "run_id": str(uuid.uuid4())[:8],
        "label": args.label,
        "arguments": vars(args),
        "system": system_metadata(),
        "summary": {
            "requests": len(results),
            "successful": len(successes),
            "failed": len(results) - len(successes),
            "error_rate": round(1 - len(successes) / max(len(results), 1), 4),
            "wall_clock_seconds": round(wall_s, 3),
            "requests_per_second": round(len(results) / wall_s, 3),
            "latency_ms": {
                "min": round(min(latencies), 3) if latencies else 0,
                "mean": round(statistics.mean(latencies), 3) if latencies else 0,
                "p50": round(percentile(latencies, 0.50), 3),
                "p90": round(percentile(latencies, 0.90), 3),
                "p95": round(percentile(latencies, 0.95), 3),
                "p99": round(percentile(latencies, 0.99), 3),
                "max": round(max(latencies), 3) if latencies else 0,
            },
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "tokens_per_second": round((input_tokens + output_tokens) / wall_s, 2),
            "fallback_count": sum(1 for r in successes if r["fallback_used"]),
            "model_distribution": models,
            "simulated_inference": True,
        },
        "samples": results,
        "limitations": [
            "Inference is served by deterministic mock providers; no GPU was used.",
            "Latency includes client/server HTTP overhead on the local machine.",
            "Cost figures are not estimated here because catalogue prices are illustrative inputs.",
        ],
    }
    await client.aclose()
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--api-key", default="aegis-sandbox-demo")
    parser.add_argument("--requests", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--strategy", default="balanced")
    parser.add_argument("--classification", default="PUBLIC")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--label", default="run")
    parser.add_argument("--output-dir", default=str(ROOT / "evidence" / "benchmark_reports"))
    args = parser.parse_args()
    report = asyncio.run(run(args))
    out = Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    json_path = out / f"{args.label}-{stamp}.json"
    csv_path = out / f"{args.label}-{stamp}.csv"
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    fields = [
        "index", "status", "latency_ms", "model", "environment", "simulated",
        "fallback_used", "reason_code", "input_tokens", "output_tokens",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(report["samples"])
    summary = report["summary"]
    print(f"run_id={report['run_id']} label={args.label} requests={summary['requests']} "
          f"success={summary['successful']} p50={summary['latency_ms']['p50']}ms "
          f"p95={summary['latency_ms']['p95']}ms rps={summary['requests_per_second']}")
    print(f"json={json_path}\ncsv={csv_path}")


if __name__ == "__main__":
    main()