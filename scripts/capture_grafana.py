"""Log in to Grafana and capture the provisioned Aegis dashboard."""

from __future__ import annotations

from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parents[1] / "evidence" / "screenshots" / "10-grafana-dashboard.png"
CHROME = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")


def main() -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=str(CHROME), headless=True, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto("http://127.0.0.1:3000/login", wait_until="networkidle", timeout=45000)
        page.fill('input[name="user"]', "admin")
        page.fill('input[name="password"]', "aegis-demo")
        page.click('button[type="submit"]')
        page.wait_for_url("http://127.0.0.1:3000/**", timeout=30000)
        page.goto(
            "http://127.0.0.1:3000/d/aegis-overview/aegis-e28094-platform-overview"
            "?orgId=1&from=now-15m&to=now&refresh=5s",
            wait_until="networkidle",
            timeout=60000,
        )
        page.wait_for_timeout(8000)
        page.evaluate(
            "document.querySelectorAll('[class*=toast],[class*=alert]').forEach(e=>e.remove())"
        )
        page.screenshot(path=str(OUT), full_page=True)
        print("captured", OUT)
        browser.close()


if __name__ == "__main__":
    main()
