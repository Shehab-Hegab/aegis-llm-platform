"""Capture real screenshots of the running Aegis UI via Playwright/Chrome.

No generated or decorative images are used; every capture is a live page.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--out", default=str(ROOT / "evidence" / "screenshots"))
    parser.add_argument("--chrome", default=str(CHROME))
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    captured: list[str] = []

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=args.chrome, headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page.goto(args.url, wait_until="networkidle", timeout=30000)
        page.wait_for_selector("#overview-cards .card", timeout=15000)

        def shot(name: str) -> None:
            path = out / name
            page.screenshot(path=str(path), full_page=True)
            captured.append(name)
            print("captured", path)

        shot("01-platform-overview.png")
        page.click('nav button[data-tab="models"]')
        page.wait_for_selector("#model-table table")
        shot("02-model-garden.png")
        page.click('nav button[data-tab="playground"]')
        page.fill("#pg-prompt", "Summarise the quarterly capacity plan.")
        page.select_option("#pg-class", "CONFIDENTIAL")
        page.click("#route-form button[type=submit]")
        page.wait_for_function(
            "document.getElementById('pg-result').textContent.includes('policy')", timeout=15000
        )
        shot("03-routing-playground-confidential.png")
        page.select_option("#pg-class", "PUBLIC")
        page.click("#route-form button[type=submit]")
        page.wait_for_function(
            "document.getElementById('pg-result').textContent.includes('completion')", timeout=15000
        )
        shot("04-routing-playground-public.png")
        page.click('nav button[data-tab="policy"]')
        page.click("#pol-run")
        page.wait_for_function(
            "document.getElementById('pol-result').textContent.includes('reason_code')", timeout=15000
        )
        shot("05-policy-simulator.png")
        page.click('nav button[data-tab="reliability"]')
        page.wait_for_selector("#rel-state")
        shot("06-reliability-lab.png")
        page.click('nav button[data-tab="benchmarks"]')
        page.wait_for_selector("#bench-list")
        shot("07-benchmark-center.png")
        page.click('nav button[data-tab="gpu"]')
        page.click("#gpu-form button[type=submit]")
        page.wait_for_function("document.getElementById('gpu-result').textContent.includes('total_gb')", timeout=15000)
        shot("08-gpu-planner.png")
        browser.close()

    index = {
        "method": "Playwright + local Chrome, headless, 1440x900, real running API",
        "url": args.url,
        "captured": captured,
        "note": "Screenshots show real API responses; benchmark and TTFT values are simulated-labelled.",
    }
    (out / "index.json").write_text(json.dumps(index, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()