"""Validação E2E autônoma Sentimentos — API + outbox + RLS (sem alterar TRI).

Credenciais só de .env.smoke.local. Evidências em experiments/smoke_e2e_sentimentos/e2e_validation/.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "smoke_e2e_sentimentos" / "e2e_validation"
OUT.mkdir(parents=True, exist_ok=True)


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
    data.update({k: v for k, v in os.environ.items() if k in data or k.startswith(("SMOKE_", "SUPABASE_", "VITE_", "DEVICE_", "CLOUD_"))})
    if not data.get("SUPABASE_URL"):
        data["SUPABASE_URL"] = data.get("VITE_SUPABASE_URL", "https://rmiaadljzxyehwyuhhgd.supabase.co")
    if not data.get("SUPABASE_ANON_KEY"):
        data["SUPABASE_ANON_KEY"] = data.get("VITE_SUPABASE_ANON_KEY", "")
    return data


def login(env: dict, email: str, password: str) -> str | None:
    r = httpx.post(
        f"{env['SUPABASE_URL']}/auth/v1/token?grant_type=password",
        headers={"apikey": env["SUPABASE_ANON_KEY"], "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=30,
    )
    return r.json().get("access_token") if r.status_code == 200 else None


def rest(env, token, method, path, json_body=None, prefer="return=representation"):
    headers = {
        "apikey": env["SUPABASE_ANON_KEY"],
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Prefer": prefer,
    }
    r = httpx.request(method, f"{env['SUPABASE_URL']}/rest/v1/{path}", headers=headers, json=json_body, timeout=30)
    try:
        body = r.json()
    except Exception:
        body = r.text[:300]
    return r.status_code, body


def record(results: list, area: str, ok: bool, evidence: str, severity: str = ""):
    results.append(
        {
            "area": area,
            "result": "PASS" if ok else "FAIL",
            "evidence": evidence,
            "severity": severity,
            "at": datetime.now(timezone.utc).isoformat(),
        }
    )


def main() -> None:
    env = load_env()
    results: list[dict] = []
    school_a = "22222222-2222-2222-2222-222222222222"
    school_b = env.get("SCHOOL_B_ID", "33333333-3333-3333-3333-333333333333")
    org = env.get("CLOUD_ORGANIZATION_ID", "11111111-1111-1111-1111-111111111111")
    tag = uuid.uuid4().hex[:6]

    # --- Auth ---
    g = login(env, env["SMOKE_GESTOR_EMAIL"], env["SMOKE_GESTOR_PASSWORD"])
    p = login(env, env["SMOKE_PROFESSOR_EMAIL"], env["SMOKE_PROFESSOR_PASSWORD"])
    m = login(env, env["SMOKE_MONITOR_EMAIL"], env["SMOKE_MONITOR_PASSWORD"])
    record(results, "Login gestor", bool(g), "JWT obtido" if g else "falha token")
    record(results, "Login professor", bool(p), "JWT obtido" if p else "falha token")
    record(results, "Login monitor", bool(m), "JWT obtido" if m else "falha token")
    if not g:
        (OUT / "results.json").write_text(json.dumps({"results": results}, indent=2), encoding="utf-8")
        print(json.dumps({"results": results}, indent=2))
        return

    # --- Gestor CRUD ---
    code, body = rest(env, g, "PATCH", f"schools?id=eq.{school_a}", {"name": "Escola Demo Sentimentos"})
    record(results, "Escola edit", code in (200, 204) or (code == 200 and body is not None), f"http={code}")

    code, body = rest(
        env,
        g,
        "POST",
        "subjects",
        {"organization_id": org, "school_id": school_a, "name": f"E2E Disc {tag}", "is_active": True},
    )
    record(results, "Disciplinas", code in (200, 201), f"http={code}")
    subject_id = body[0]["id"] if isinstance(body, list) and body else None

    code, body = rest(
        env,
        g,
        "POST",
        "class_groups",
        {
            "organization_id": org,
            "school_id": school_a,
            "name": f"E2E Turma {tag}",
            "year_label": "8º",
            "shift": "Manhã",
            "is_active": True,
        },
    )
    record(results, "Turmas", code in (200, 201), f"http={code}")
    class_id = body[0]["id"] if isinstance(body, list) and body else None

    code, body = rest(
        env,
        g,
        "POST",
        "students",
        {"organization_id": org, "school_id": school_a, "full_name": f"Aluno E2E {tag}", "is_active": True},
    )
    record(results, "Alunos", code in (200, 201), f"http={code}")
    student_id = body[0]["id"] if isinstance(body, list) and body else None

    if student_id and class_id:
        code, body = rest(
            env,
            g,
            "POST",
            "enrollments",
            {
                "organization_id": org,
                "school_id": school_a,
                "student_id": student_id,
                "class_group_id": class_id,
                "status": "active",
            },
        )
        record(results, "Matrículas", code in (200, 201), f"http={code}")
        if isinstance(body, list) and body:
            eid = body[0]["id"]
            code2, _ = rest(env, g, "PATCH", f"enrollments?id=eq.{eid}", {"status": "withdrawn"})
            record(results, "Matrícula withdraw", code2 in (200, 204), f"http={code2}")
            rest(env, g, "PATCH", f"enrollments?id=eq.{eid}", {"status": "active"})
    else:
        record(results, "Matrículas", False, "missing ids", "P1")

    prof_uid = env.get("PROFESSOR_UID", "994126e2-f0b7-544e-867e-0f580f256f8e")
    if class_id and subject_id:
        code, body = rest(
            env,
            g,
            "POST",
            "teacher_assignments",
            {
                "organization_id": org,
                "school_id": school_a,
                "class_group_id": class_id,
                "profile_id": prof_uid,
                "subject_id": subject_id,
                "is_primary": True,
            },
        )
        record(results, "Professor assign", code in (200, 201), f"http={code}")

    code, body = rest(
        env,
        g,
        "POST",
        "rooms",
        {"organization_id": org, "school_id": school_a, "name": f"Sala E2E {tag}", "is_active": True},
    )
    record(results, "Salas", code in (200, 201), f"http={code}")
    room_id = body[0]["id"] if isinstance(body, list) and body else None

    # Device associate room
    code, body = rest(env, g, "GET", "edge_devices?select=id,device_code,room_id")
    devices = body if isinstance(body, list) else []
    if devices and room_id:
        did = devices[0]["id"]
        code, _ = rest(env, g, "PATCH", f"edge_devices?id=eq.{did}", {"room_id": room_id})
        record(results, "Devices", code in (200, 204), f"http={code} device={devices[0].get('device_code')}")
    else:
        record(results, "Devices", bool(devices), f"count={len(devices)}")

    if room_id:
        code, body = rest(
            env,
            g,
            "POST",
            "cameras",
            {
                "organization_id": org,
                "school_id": school_a,
                "room_id": room_id,
                "label": f"Cam E2E {tag}",
                "edge_camera_id": f"e2e-{tag}",
                "is_active": True,
            },
        )
        record(results, "Câmeras", code in (200, 201), f"http={code}")

    # Equipe invite
    inv_email = f"e2e.prof.{tag}@sentimentos.test"
    tok = g
    inv = httpx.post(
        f"{env['SUPABASE_URL']}/functions/v1/admin-invite-user",
        headers={
            "Authorization": f"Bearer {tok}",
            "apikey": env["SUPABASE_ANON_KEY"],
            "Content-Type": "application/json",
        },
        json={
            "email": inv_email,
            "full_name": f"Prof E2E {tag}",
            "role": "professor",
            "school_id": school_a,
            "temporary_password": f"Tmp{tag}Pass1!",
        },
        timeout=60,
    )
    record(results, "Equipe invite", inv.status_code == 200 and inv.json().get("ok"), f"http={inv.status_code}")

    # RLS
    code, body = rest(env, g, "GET", f"schools?id=eq.{school_b}&select=id")
    record(results, "RLS gestor school B", code == 200 and body == [], f"rows={body}")
    code, _ = rest(
        env,
        g,
        "POST",
        "subjects",
        {"organization_id": org, "school_id": school_b, "name": "Fail", "is_active": True},
    )
    record(results, "RLS gestor write B", code in (401, 403), f"http={code}")

    if p:
        code, body = rest(env, p, "GET", "class_groups?select=id")
        ids = [r["id"] for r in body] if isinstance(body, list) else []
        record(
            results,
            "Professor turmas",
            code == 200 and "44444444-4444-4444-4444-444444444444" not in ids,
            f"ids={ids}",
        )
        code, _ = rest(
            env,
            p,
            "POST",
            "students",
            {"organization_id": org, "school_id": school_a, "full_name": "X", "is_active": True},
        )
        record(results, "Professor write negado", code in (401, 403), f"http={code}")

    if m:
        code, _ = rest(
            env,
            m,
            "POST",
            "class_groups",
            {"organization_id": org, "school_id": school_a, "name": "X", "is_active": True},
        )
        record(results, "Monitor write negado", code in (401, 403), f"http={code}")
        code, body = rest(env, m, "GET", "schools?select=name")
        record(results, "Monitor read escola", code == 200 and isinstance(body, list) and len(body) >= 1, f"http={code}")

    # Histórico / relatório
    code, body = rest(env, g, "GET", "class_sessions?select=id,title,status&order=started_at.desc&limit=5")
    record(results, "Histórico", code == 200 and isinstance(body, list) and len(body) > 0, f"n={len(body) if isinstance(body, list) else 0}")
    if isinstance(body, list) and body:
        sid = body[0]["id"]
        code2, snaps = rest(env, g, "GET", f"session_report_snapshots?session_id=eq.{sid}&select=id,is_final")
        record(results, "Relatório snapshot", code2 == 200, f"snaps={len(snaps) if isinstance(snaps, list) else snaps}")

    # Sync product lane on DB copy (offline simulation)
    src = ROOT / "data" / "dulino_edge.db"
    copy = OUT / "edge_copy_for_sync.db"
    if src.exists():
        if copy.exists():
            copy.unlink()
        shutil.copy2(src, copy)
        os.environ["SQLITE_PATH"] = str(copy)
        os.environ.pop("SUPABASE_URL", None)
        from app.config import reload_settings
        from app.db.init_db import close_session, get_session, reset_db_singleton
        from app.db.repo import EventRepository
        from app.services.session_persistence import (
            enqueue_class_session_upsert,
            enqueue_report_snapshot,
            enqueue_session_event_upsert,
        )
        from app.sync.worker import SyncWorker

        reset_db_singleton()
        reload_settings()

        session_id = str(uuid.uuid4())
        event_id = str(uuid.uuid4())
        t0 = time.time()
        # offline
        real_ingest = os.environ.get("SUPABASE_INGEST_URL") or env.get("SUPABASE_INGEST_URL", "")
        os.environ["SUPABASE_INGEST_URL"] = "https://127.0.0.1:9/functions/v1/ingest-events"
        reload_settings()
        enqueue_class_session_upsert(session_id=session_id, status="active", started_at=t0, title=f"E2E Offline {tag}")
        enqueue_session_event_upsert(
            {"event_id": event_id, "session_id": session_id, "event_type": "phone_use", "started_at": t0},
            lifecycle="open",
        )
        enqueue_report_snapshot(session_id=session_id, report={"e2e": True, "tag": tag}, captured_at=t0 + 1)

        class FailClient:
            async def send_event(self, payload):
                return False

        w = SyncWorker(client=FailClient())
        w.retry_backoff = 0
        w.retry_attempts = 1
        asyncio.run(w.sync_batch())
        s = get_session()
        try:
            pending = EventRepository(s).get_outbox_lane_stats()
        finally:
            close_session(s)
        record(
            results,
            "Sync offline pending",
            pending.get("product_pending", 0) >= 1,
            f"lanes={pending}",
        )

        # online
        os.environ["SUPABASE_INGEST_URL"] = real_ingest or env.get("SUPABASE_INGEST_URL", "")
        # ensure anon/token from env files loaded into process for Settings
        for k in ("DEVICE_TOKEN", "SUPABASE_ANON_KEY", "CLOUD_ORGANIZATION_ID", "CLOUD_SCHOOL_ID", "DEVICE_ID"):
            if env.get(k):
                os.environ[k] = env[k]
        reload_settings()
        reset_db_singleton()

        class LiveClient:
            def __init__(self):
                from app.sync.client import SupabaseClient

                self.inner = SupabaseClient()
                self.ok = 0

            async def send_event(self, payload):
                ok = await self.inner.send_event(payload)
                if ok:
                    self.ok += 1
                return ok

        live = LiveClient()
        w2 = SyncWorker(client=live)
        w2.retry_backoff = 0
        w2.batch_size = 20
        for _ in range(5):
            asyncio.run(w2.sync_batch())
            if live.ok >= 3:
                break
            time.sleep(0.3)

        # verify cloud IDs
        # use service via REST with device ingest already done; check as gestor
        code, rows = rest(env, g, "GET", f"class_sessions?id=eq.{session_id}&select=id,title")
        code_e, erows = rest(env, g, "GET", f"session_events?id=eq.{event_id}&select=id,session_id")
        id_ok = (
            code == 200
            and isinstance(rows, list)
            and len(rows) == 1
            and rows[0]["id"] == session_id
            and code_e == 200
            and isinstance(erows, list)
            and len(erows) == 1
            and erows[0]["id"] == event_id
        )
        record(results, "Sync online", id_ok and live.ok >= 2, f"sent={live.ok} session_cloud={rows} event_cloud={erows}")
        record(results, "Session ID parity", id_ok, f"edge={session_id}")
    else:
        record(results, "Sync offline pending", False, "dulino_edge.db ausente", "LIMITAÇÃO")
        record(results, "Sync online", False, "dulino_edge.db ausente", "LIMITAÇÃO")

    # Backend live endpoints if up
    for base in ("http://127.0.0.1:8000", "http://127.0.0.1:8080"):
        try:
            r = httpx.get(f"{base}/health", timeout=3)
            if r.status_code == 200:
                record(results, "Backend health", True, f"{base} {r.json()}")
                for path in ("/api/v1/live/status", "/debug/vision"):
                    rr = httpx.get(f"{base}{path}", timeout=5, follow_redirects=True)
                    record(results, f"Endpoint {path}", rr.status_code < 500, f"http={rr.status_code}")
                break
        except Exception as e:
            continue
    else:
        record(results, "Backend health", False, "nenhum servidor em 8000/8080", "LIMITAÇÃO DE AMBIENTE")

    report = {
        "started": datetime.now(timezone.utc).isoformat(),
        "results": results,
        "pass_count": sum(1 for r in results if r["result"] == "PASS"),
        "fail_count": sum(1 for r in results if r["result"] == "FAIL"),
    }
    (OUT / "api_rls_sync_results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
