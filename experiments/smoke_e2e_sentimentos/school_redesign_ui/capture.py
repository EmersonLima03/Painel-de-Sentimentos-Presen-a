"""Captura screenshots do redesign Escola (UI only)."""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("FE_URL", "http://127.0.0.1:8000/dashboard")


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(BASE, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1200)
        page.get_by_role("button", name="Escola").click()
        page.wait_for_timeout(2500)

        page.screenshot(path=str(OUT / "01_full_page.png"), full_page=True)
        page.screenshot(path=str(OUT / "02_viewport_top.png"))

        for sel, name in [
            (".sch-page-header", "03_header.png"),
            (".sch-kpi-grid", "04_kpis.png"),
            (".sch-grid-2", "05_session_device.png"),
            (".sch-card--future", "06_future.png"),
        ]:
            loc = page.locator(sel).first
            if loc.count():
                try:
                    loc.screenshot(path=str(OUT / name))
                except Exception as e:
                    print(f"skip {name}: {e}")

        has_v2 = page.locator(".school-view--v2").count() > 0
        h1 = page.locator("h1").first.inner_text() if page.locator("h1").count() else ""
        print({"ok": True, "has_v2": has_v2, "h1": h1, "out": str(OUT)})
        browser.close()


if __name__ == "__main__":
    main()
