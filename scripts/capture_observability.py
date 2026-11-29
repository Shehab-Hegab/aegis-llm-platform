"""Capture real Prometheus targets and Grafana dashboard screenshots."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default=str(ROOT / "evidence" / "screenshots"))
    parser.add_argument("--chrome", default=str(CHROME))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    captured: list[str] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto("http://127.0.0.1:9090/targets", wait_until="networkidle", timeout=45000)
        page.wait_for_selector("table", timeout=20000)
        path = out / "09-prometheus-targets.png"
        page.screenshot(path=str(path), full_page=True)
        captured.append(path.name)
        print("captured", path)

        page.goto(
            "http://127.0.0.1:3000/d/aegis-overview/aegis-e28094-platform-overview"
            "?orgId=1&from=now-30m&to=now&refresh=5s",
            wait_until="networkidle",
            timeout=60000,
        )
        page.wait_for_timeout(5000)
        path = out / "10-grafana-dashboard.png"
        page.screenshot(path=str(path), full_page=True)
        captured.append(path.name)
        print("captured", path)
        browser.close()
    (out / "observability_index.json").write_text(
        json.dumps(
            {
                "method": "Prometheus 2.54.1 + Grafana 11.2.0 binaries, headless Chrome",
                "prometheus_target": "http://127.0.0.1:9090/targets",
                "grafana_dashboard": "/d/aegis-overview/aegis-e28094-platform-overview",
                "captured": captured,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()