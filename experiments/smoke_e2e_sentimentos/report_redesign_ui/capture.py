"""Captura screenshots do redesign Relatórios (UI only)."""
from __future__ import annotations

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("FE_URL", "http://127.0.0.1:8000/dashboard")


def main() -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1100})
        page.goto(BASE, wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1500)
        page.get_by_role("button", name="Relatórios").click()
        page.wait_for_timeout(2500)

        page.screenshot(path=str(OUT / "01_full_page.png"), full_page=True)
        page.screenshot(path=str(OUT / "02_viewport_top.png"))

        for sel, name in [
            (".rpt-page-header", "03_header.png"),
            (".rpt-kpi-grid", "04_kpis.png"),
            (".rpt-grid-2", "05_attention_expression.png"),
            (".timeline-card", "06_timeline.png"),
            (".signals-card", "07_signals.png"),
            (".students-card", "08_students.png"),
        ]:
            loc = page.locator(sel).first
            if loc.count():
                try:
                    loc.screenshot(path=str(OUT / name))
                except Exception as e:
                    print(f"skip {name}: {e}")

        students = page.locator(".students-card").first
        if students.count():
            students.scroll_into_view_if_needed()
            page.wait_for_timeout(400)
            page.screenshot(path=str(OUT / "09_viewport_students.png"))

        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(300)
        page.screenshot(path=str(OUT / "10_viewport_bottom.png"))

        has_v2 = page.locator(".report-view--v2").count() > 0
        title = page.locator("h1").first.inner_text() if page.locator("h1").count() else ""
        print({"ok": True, "has_v2": has_v2, "h1": title, "out": str(OUT)})
        browser.close()


if __name__ == "__main__":
    main()
