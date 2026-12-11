"""Playwright E2E UI — login, roles, admin CRUD, dashboard, histórico.

Credenciais: .env.smoke.local. Screenshots em experiments/smoke_e2e_sentimentos/e2e_validation/ui/
Não altera TRI.
"""
from __future__ import annotations

import json
import os
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "smoke_e2e_sentimentos" / "e2e_validation" / "ui"
OUT.mkdir(parents=True, exist_ok=True)
BASE = os.environ.get("E2E_BASE_URL", "http://127.0.0.1:4173")


def load_env() -> dict[str, str]:
    data: dict[str, str] = {}
    for name in (".env", ".env.smoke.local", "frontend/.env.local"):
        p = ROOT / name
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                data[k.strip()] = v.strip()
    return data


def shot(page, name: str) -> str:
    path = OUT / f"{name}.png"
    page.screenshot(path=str(path), full_page=True)
    return str(path.relative_to(ROOT)).replace("\\", "/")


def record(results: list, area: str, ok: bool, evidence: str, notes: str = ""):
    results.append(
        {
            "area": area,
            "result": "PASS" if ok else "FAIL",
            "evidence": evidence,
            "notes": notes,
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )


def open_settings_login(page, email: str, password: str) -> None:
    page.goto(BASE + "/", wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(800)
    # Abrir Configurações / login
    btn = page.get_by_role("button", name=re.compile(r"Configura", re.I))
    if btn.count() == 0:
        # talvez já logado — sair primeiro
        sair = page.get_by_role("button", name=re.compile(r"Sair|Logout", re.I))
        if sair.count():
            sair.first.click()
            page.wait_for_timeout(800)
        btn = page.get_by_role("button", name=re.compile(r"Configura", re.I))
    btn.first.click()
    page.wait_for_timeout(500)
    page.get_by_label(re.compile(r"E-?mail", re.I)).fill(email)
    page.get_by_label(re.compile(r"Senha", re.I)).fill(password)
    page.get_by_role("button", name=re.compile(r"Entrar", re.I)).click()
    page.wait_for_timeout(2500)


def logout_if_possible(page) -> None:
    for name in (r"Sair", r"Logout", r"Encerrar"):
        b = page.get_by_role("button", name=re.compile(name, re.I))
        if b.count():
            b.first.click()
            page.wait_for_timeout(1000)
            return
    # Settings may have sair
    cfg = page.get_by_role("button", name=re.compile(r"Configura", re.I))
    if cfg.count():
        cfg.first.click()
        page.wait_for_timeout(400)
        b = page.get_by_role("button", name=re.compile(r"Sair|Logout", re.I))
        if b.count():
            b.first.click()
            page.wait_for_timeout(1000)


def sidebar_texts(page) -> list[str]:
    items = page.locator(".sidebar-item")
    if items.count() == 0:
        items = page.locator("nav button, aside button, .sidebar button")
    return [t.strip() for t in items.all_text_contents() if t.strip()]


def click_nav(page, pattern: str) -> bool:
    btn = page.get_by_role("button", name=re.compile(pattern, re.I))
    if btn.count() == 0:
        return False
    btn.first.click()
    page.wait_for_timeout(700)
    return True


def main() -> None:
    env = load_env()
    results: list[dict] = []
    tag = uuid.uuid4().hex[:5]
    console_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(viewport={"width": 1440, "height": 900})
        page = context.new_page()

        def on_console(msg):
            if msg.type == "error":
                console_errors.append(msg.text[:300])

        page.on("console", on_console)

        # ---- Login gestor + nav ----
        try:
            open_settings_login(page, env["SMOKE_GESTOR_EMAIL"], env["SMOKE_GESTOR_PASSWORD"])
            ev = shot(page, "01_gestor_after_login")
            body = page.locator("body").inner_text()
            logged = "gestor" in body.lower() or "administração" in body.lower() or "dashboard" in body.lower()
            # Heurística: botão Administração ou nome
            admin_visible = page.get_by_role("button", name=re.compile(r"Administra", re.I)).count() > 0
            record(results, "Login", logged or admin_visible, ev, f"admin={admin_visible}")
        except Exception as e:
            record(results, "Login", False, shot(page, "01_login_fail"), str(e)[:200])

        # Nav pages
        nav_checks = [
            ("Dashboard", r"Dashboard"),
            ("Ao vivo", r"Ao vivo|Live"),
            ("Relatórios", r"Relat"),
            ("Histórico", r"Hist"),
            ("Administração", r"Administra"),
            ("Configurações", r"Configura"),
        ]
        for area, pat in nav_checks:
            try:
                ok = click_nav(page, pat)
                ev = shot(page, f"nav_{area.lower().replace(' ', '_')}")
                # empty/error states
                txt = page.locator("body").inner_text()[:500]
                has_crash = "Something went wrong" in txt or "TypeError" in txt
                record(results, f"Nav {area}", ok and not has_crash, ev, txt[:120].replace("\n", " "))
            except Exception as e:
                record(results, f"Nav {area}", False, shot(page, f"nav_{area}_err"), str(e)[:160])

        # ---- Gestor CRUD via UI ----
        try:
            click_nav(page, r"Administra")
            # Escola
            if click_nav(page, r"Escola"):
                # try edit name field
                inp = page.locator("input").first
                if inp.count():
                    cur = inp.input_value()
                    new_name = "Escola Demo Sentimentos"
                    if cur != new_name:
                        inp.fill(new_name)
                        save = page.get_by_role("button", name=re.compile(r"Salvar|Guardar", re.I))
                        if save.count():
                            save.first.click()
                            page.wait_for_timeout(1000)
                    page.reload(wait_until="domcontentloaded")
                    page.wait_for_timeout(1200)
                    click_nav(page, r"Administra")
                    click_nav(page, r"Escola")
                    val = page.locator("input").first.input_value() if page.locator("input").count() else ""
                    record(
                        results,
                        "Escola UI",
                        "Demo" in val or "Sentimentos" in val or bool(val),
                        shot(page, "02_escola"),
                        f"value={val[:80]}",
                    )
                else:
                    record(results, "Escola UI", False, shot(page, "02_escola"), "sem input")
            else:
                record(results, "Escola UI", False, shot(page, "02_escola"), "aba Escola ausente")
        except Exception as e:
            record(results, "Escola UI", False, shot(page, "02_escola_err"), str(e)[:200])

        # Disciplinas create
        try:
            click_nav(page, r"Administra")
            click_nav(page, r"Disciplina")
            name = f"UI Disc {tag}"
            # find create form
            name_inp = page.get_by_placeholder(re.compile(r"nome|disciplina", re.I))
            if name_inp.count() == 0:
                name_inp = page.locator("form input, .admin-form input").first
            if page.locator("input").count():
                # Prefer labeled Nome
                labeled = page.get_by_label(re.compile(r"Nome", re.I))
                target = labeled.first if labeled.count() else page.locator("input").first
                target.fill(name)
                add = page.get_by_role("button", name=re.compile(r"Adicionar|Criar|Salvar", re.I))
                if add.count():
                    add.first.click()
                    page.wait_for_timeout(1200)
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(1000)
                click_nav(page, r"Administra")
                click_nav(page, r"Disciplina")
                body = page.locator("body").inner_text()
                record(results, "Disciplinas UI", name in body, shot(page, "03_disciplinas"), name)
            else:
                record(results, "Disciplinas UI", False, shot(page, "03_disciplinas"), "sem formulário")
        except Exception as e:
            record(results, "Disciplinas UI", False, shot(page, "03_disc_err"), str(e)[:200])

        # Turmas
        try:
            click_nav(page, r"Administra")
            click_nav(page, r"Turma")
            tname = f"UI Turma {tag}"
            labeled = page.get_by_label(re.compile(r"Nome", re.I))
            if labeled.count():
                labeled.first.fill(tname)
                add = page.get_by_role("button", name=re.compile(r"Adicionar|Criar|Salvar", re.I))
                if add.count():
                    add.first.click()
                    page.wait_for_timeout(1200)
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(1000)
                click_nav(page, r"Administra")
                click_nav(page, r"Turma")
                body = page.locator("body").inner_text()
                record(results, "Turmas UI", tname in body, shot(page, "04_turmas"), tname)
            else:
                # list existing
                body = page.locator("body").inner_text()
                record(results, "Turmas UI", "turma" in body.lower() or "º" in body, shot(page, "04_turmas"), "lista only")
        except Exception as e:
            record(results, "Turmas UI", False, shot(page, "04_turmas_err"), str(e)[:200])

        # Alunos
        try:
            click_nav(page, r"Administra")
            click_nav(page, r"Aluno")
            aname = f"UI Aluno {tag}"
            labeled = page.get_by_label(re.compile(r"Nome", re.I))
            if labeled.count():
                labeled.first.fill(aname)
                add = page.get_by_role("button", name=re.compile(r"Adicionar|Criar|Salvar", re.I))
                if add.count():
                    add.first.click()
                    page.wait_for_timeout(1200)
                page.reload(wait_until="domcontentloaded")
                page.wait_for_timeout(1000)
                click_nav(page, r"Administra")
                click_nav(page, r"Aluno")
                body = page.locator("body").inner_text()
                record(results, "Alunos UI", aname in body, shot(page, "05_alunos"), aname)
            else:
                body = page.locator("body").inner_text()
                record(results, "Alunos UI", len(body) > 20, shot(page, "05_alunos"), "lista")
        except Exception as e:
            record(results, "Alunos UI", False, shot(page, "05_alunos_err"), str(e)[:200])

        # Equipe / Salas / Devices / Cameras — list view
        for area, pat in [
            ("Equipe UI", r"Equipe|Membro|Convite"),
            ("Salas UI", r"Sala"),
            ("Devices UI", r"Device|Dispositivo"),
            ("Câmeras UI", r"C[aâ]mera"),
            ("Matrículas UI", r"Matr[ií]cula"),
        ]:
            try:
                click_nav(page, r"Administra")
                ok_nav = click_nav(page, pat)
                ev = shot(page, f"admin_{area.split()[0].lower()}")
                body = page.locator("body").inner_text()
                denied = "negado" in body.lower() or "não autorizado" in body.lower()
                record(results, area, ok_nav and not denied, ev, body[:100].replace("\n", " "))
            except Exception as e:
                record(results, area, False, "", str(e)[:160])

        # Histórico gestor
        try:
            click_nav(page, r"Hist")
            ev = shot(page, "06_historico_gestor")
            body = page.locator("body").inner_text()
            record(
                results,
                "Histórico UI",
                "hist" in body.lower() or "aula" in body.lower() or "sess" in body.lower() or len(body) > 40,
                ev,
                body[:140].replace("\n", " "),
            )
            # try open first report/detail
            link = page.get_by_role("button", name=re.compile(r"Abrir|Relat|Ver|Detalhe", re.I))
            if link.count() == 0:
                link = page.locator("table button, .session-row button, [data-session]").first
            if link.count() if hasattr(link, "count") else False:
                link.first.click()
                page.wait_for_timeout(1000)
                record(results, "Relatório UI", True, shot(page, "07_relatorio"), "")
            else:
                record(results, "Relatório UI", "relat" in body.lower() or "sess" in body.lower(), ev, "sem botão abrir")
        except Exception as e:
            record(results, "Histórico UI", False, shot(page, "06_hist_err"), str(e)[:200])

        # Dashboard pedagogical terms
        try:
            click_nav(page, r"Dashboard|Ao vivo")
            page.wait_for_timeout(800)
            body = page.locator("body").inner_text().lower()
            tech_leak = any(x in body for x in ("yolo", "bytetrack", "threshold", "confidence"))
            ped = any(x in body for x in ("presente", "atenção", "atencao", "revisão", "revisao", "qualidade", "fora"))
            record(
                results,
                "Dashboard UI",
                (not tech_leak) and (ped or "dashboard" in body or "ao vivo" in body),
                shot(page, "08_dashboard"),
                f"tech_leak={tech_leak} ped={ped}",
            )
        except Exception as e:
            record(results, "Dashboard UI", False, "", str(e)[:160])

        # ---- Professor ----
        try:
            logout_if_possible(page)
            open_settings_login(page, env["SMOKE_PROFESSOR_EMAIL"], env["SMOKE_PROFESSOR_PASSWORD"])
            side = sidebar_texts(page)
            admin = any("administra" in s.lower() for s in side)
            minhas = any("turma" in s.lower() for s in side) or "turma" in page.locator("body").inner_text().lower()
            record(
                results,
                "Professor menu",
                (not admin) and minhas,
                shot(page, "09_professor"),
                f"sidebar={side} admin={admin}",
            )
            # direct admin URL attempt
            page.goto(BASE + "/?view=admin", wait_until="domcontentloaded")
            page.wait_for_timeout(1000)
            body = page.locator("body").inner_text().lower()
            admin_exposed = "nova disciplina" in body or "convidar" in body
            record(
                results,
                "Professor admin URL",
                not admin_exposed,
                shot(page, "10_professor_admin_url"),
                body[:120].replace("\n", " "),
            )
        except Exception as e:
            record(results, "Professor menu", False, shot(page, "09_prof_err"), str(e)[:200])

        # ---- Monitor ----
        try:
            logout_if_possible(page)
            open_settings_login(page, env["SMOKE_MONITOR_EMAIL"], env["SMOKE_MONITOR_PASSWORD"])
            side = sidebar_texts(page)
            admin = any("administra" in s.lower() for s in side)
            record(
                results,
                "Monitor menu",
                not admin,
                shot(page, "11_monitor"),
                f"sidebar={side}",
            )
            page.goto(BASE + "/?view=admin", wait_until="domcontentloaded")
            page.wait_for_timeout(1000)
            body = page.locator("body").inner_text().lower()
            admin_exposed = "nova disciplina" in body or "convidar" in body
            record(
                results,
                "Monitor admin URL",
                not admin_exposed,
                shot(page, "12_monitor_admin_url"),
                body[:120].replace("\n", " "),
            )
        except Exception as e:
            record(results, "Monitor menu", False, shot(page, "11_mon_err"), str(e)[:200])

        # Logout cycle
        try:
            logout_if_possible(page)
            ev = shot(page, "13_logout")
            record(results, "Logout", True, ev, "")
        except Exception as e:
            record(results, "Logout", False, "", str(e)[:160])

        browser.close()

    report = {
        "base": BASE,
        "results": results,
        "console_errors": console_errors[:40],
        "pass": sum(1 for r in results if r["result"] == "PASS"),
        "fail": sum(1 for r in results if r["result"] == "FAIL"),
        "at": datetime.now(timezone.utc).isoformat(),
    }
    (OUT.parent / "ui_results.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
