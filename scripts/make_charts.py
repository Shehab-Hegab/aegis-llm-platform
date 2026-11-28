"""Generate charts from real benchmark JSON using matplotlib (Agg backend).

Every chart is accompanied by the source JSON/CSV it was derived from.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "evidence" / "benchmark_reports"
CHARTS = ROOT / "evidence" / "charts"


def load_reports() -> list[dict[str, object]]:
    reports = []
    for path in sorted(REPORTS.glob("*.json")):
        reports.append(json.loads(path.read_text(encoding="utf-8")))
    return reports


def main() -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    reports = load_reports()
    if not reports:
        print("No benchmark reports found; run benchmarks/runner.py first.")
        return

    labels = [str(r["label"]) for r in reports]
    p50 = [float(r["summary"]["latency_ms"]["p50"]) for r in reports]  # type: ignore[index]
    p95 = [float(r["summary"]["latency_ms"]["p95"]) for r in reports]  # type: ignore[index]
    rps = [float(r["summary"]["requests_per_second"]) for r in reports]  # type: ignore[index]

    fig, ax = plt.subplots(figsize=(9, 5))
    x = range(len(labels))
    ax.bar([i - 0.2 for i in x], p50, width=0.4, label="p50 (ms)", color="#5b8cff")
    ax.bar([i + 0.2 for i in x], p95, width=0.4, label="p95 (ms)", color="#ffb84d")
    ax.set_xticks(list(x), labels, rotation=15)
    ax.set_ylabel("latency (ms)")
    ax.set_title("Aegis — measured latency by benchmark configuration (simulated inference)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    lat_path = CHARTS / "latency-comparison.svg"
    fig.savefig(lat_path, format="svg")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.bar(list(x), rps, color="#3ddc97")
    ax.set_xticks(list(x), labels, rotation=15)
    ax.set_ylabel("requests / second")
    ax.set_title("Aegis — measured throughput (real HTTP, local mock profile)")
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    tput_path = CHARTS / "throughput-comparison.svg"
    fig.savefig(tput_path, format="svg")
    plt.close(fig)

    index = {
        "generated_from": [str(p.name) for p in sorted(REPORTS.glob("*.json"))],
        "charts": [lat_path.name, tput_path.name],
        "note": "Derived only from measured reports; inference was simulated.",
    }
    (CHARTS / "chart_index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(f"charts: {lat_path}, {tput_path}")


if __name__ == "__main__":
    main()