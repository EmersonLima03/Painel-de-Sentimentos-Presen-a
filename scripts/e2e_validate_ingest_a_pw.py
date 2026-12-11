"""Validação ingest A + regressão live/LXP sem depender de nav admin no PW."""
from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
FACE = ROOT.parent / "_facial_enroll_prod"
OUT = FACE / "results" / "e2e_ingest_a"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("PRESENCA_BASE", "https://presenca.sistemadulino.com.br")
LOCAL = "http://127.0.0.1:8000"


def load_env():
    for p in (ROOT / ".env.smoke.local", ROOT / ".env"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main() -> int:
    load_env()
    report = {"started_at": datetime.now(timezone.utc).isoformat(), "ok": False, "checks": {}}

    # Auth ingest
    env = {}
    for p in (ROOT / ".env",):
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    r = httpx.post(
        f"{env['SUPABASE_INGEST_URL']}?token={env['DEVICE_TOKEN']}",
        headers={
            "Content-Type": "application/json",
            "apikey": env["SUPABASE_ANON_KEY"],
            "Authorization": f"Bearer {env['SUPABASE_ANON_KEY']}",
        },
        json={
            "event_type": "device_heartbeat",
            "event_id": f"validate-hb:{int(time.time())}",
            "last_seen_at": datetime.now(timezone.utc).isoformat(),
            "app_version": "validate-ingest-a",
        },
        timeout=20,
    )
    body = r.json()
    report["checks"]["ingest_auth"] = {"http": r.status_code, "body": body}
    assert r.status_code == 200 and body.get("ok") is True

    health = httpx.get(f"{LOCAL}/health", timeout=10).json()
    live = httpx.get(f"{LOCAL}/api/v1/live/status", timeout=10).json()
    ctx = httpx.get(f"{LOCAL}/api/v1/sessions/current-context", timeout=10).json()
    homolog = httpx.get(f"{LOCAL}/api/v1/homolog/lxp", timeout=15).json()
    report["checks"]["edge"] = {
        "status": health.get("status"),
        "faiss": health.get("faiss_enabled"),
        "embeddings": (health.get("presence_debug") or {}).get("matcher_embeddings"),
        "present": (live.get("kpis") or {}).get("present"),
        "attention_index": (live.get("kpis") or {}).get("attention_index"),
        "lesson": (live.get("lesson_context") or {}).get("external_lesson_id"),
        "occ": (ctx.get("context") or {}).get("lesson_occurrence_id"),
        "title": ctx.get("title"),
    }
    report["checks"]["lxp"] = homolog.get("outbox_summary")

    # Playwright: login + ao vivo + relatórios + LXP (sem Admin encoding)
    email = os.environ["SMOKE_GESTOR_EMAIL"]
    password = os.environ["SMOKE_GESTOR_PASSWORD"]
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_context(ignore_https_errors=True, viewport={"width": 1440, "height": 900}).new_page()
        page.goto(f"{BASE}/dashboard", wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(1500)
        if page.locator('input[type="email"]').count():
            page.fill('input[type="email"]', email)
            page.fill('input[type="password"]', password)
            page.locator('button[type="submit"]').first.click()
            page.wait_for_timeout(3000)
        page.screenshot(path=str(OUT / "01_login.png"), full_page=True)
        # se login ok, deve haver nav
        body_txt = page.inner_text("body")
        report["checks"]["ui_login"] = {
            "has_ao_vivo": "Ao vivo" in body_txt,
            "has_email": email.split("@")[0] in body_txt or "gestor" in body_txt.lower(),
            "snippet": body_txt[:400],
        }
        # Clique por texto parcial via JS (robusto a encoding)
        page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const live = btns.find(b => (b.textContent||'').includes('Ao vivo'));
              if (live) live.click();
            }"""
        )
        page.wait_for_timeout(2500)
        page.screenshot(path=str(OUT / "02_ao_vivo.png"), full_page=True)
        page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const r = btns.find(b => (b.textContent||'').includes('Relat'));
              if (r) r.click();
            }"""
        )
        page.wait_for_timeout(2000)
        page.screenshot(path=str(OUT / "03_relatorios.png"), full_page=True)
        page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const r = btns.find(b => (b.textContent||'').includes('LXP'));
              if (r) r.click();
            }"""
        )
        page.wait_for_timeout(3000)
        page.screenshot(path=str(OUT / "04_lxp.png"), full_page=True)
        # iniciar aula via API (mesmo endpoint da UI) se contexto já existir, só confirma
        # tenta Admin via JS
        page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const a = btns.find(b => (b.textContent||'').includes('Administra'));
              if (a) a.click();
            }"""
        )
        page.wait_for_timeout(1000)
        page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const a = btns.find(b => (b.textContent||'').trim() === 'Aulas');
              if (a) a.click();
            }"""
        )
        page.wait_for_timeout(1500)
        page.screenshot(path=str(OUT / "05_aulas.png"), full_page=True)
        started = page.evaluate(
            """() => {
              const btns = [...document.querySelectorAll('button')];
              const s = btns.find(b => (b.textContent||'').includes('Iniciar aula'));
              if (!s) return false;
              s.click();
              return true;
            }"""
        )
        page.wait_for_timeout(3500)
        page.screenshot(path=str(OUT / "06_after_start.png"), full_page=True)
        report["checks"]["ui_start_clicked"] = bool(started)
        browser.close()

    # pós-sync
    time.sleep(12)
    ctx2 = httpx.get(f"{LOCAL}/api/v1/sessions/current-context", timeout=10).json()
    live2 = httpx.get(f"{LOCAL}/api/v1/live/status", timeout=10).json()
    report["checks"]["after"] = {
        "title": ctx2.get("title"),
        "occ": (ctx2.get("context") or {}).get("lesson_occurrence_id"),
        "present": (live2.get("kpis") or {}).get("present"),
        "lesson": (live2.get("lesson_context") or {}).get("external_lesson_id"),
    }
    report["ok"] = bool(
        report["checks"]["ingest_auth"]["http"] == 200
        and report["checks"]["edge"]["faiss"]
        and report["checks"]["edge"]["present"]
        and report["checks"]["lxp"]
        and report["checks"]["after"]["occ"]
    )
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    (OUT / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "out": str(OUT), "checks": report["checks"]}, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
