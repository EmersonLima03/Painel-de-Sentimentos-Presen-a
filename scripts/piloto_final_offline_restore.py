"""Fase offline→restore com override temporário de LXP_SIM_ATTENDANCE_URL.

Anterior: URL real do Simulator
Temporário: http://127.0.0.1:1/blocked (porta fechada)
Restaurar: URL original + restart Edge com boot_edge_piloto.ps1
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/smoke_e2e_sentimentos/piloto/final_offline_online"
EDGE = "http://127.0.0.1:8000"
SIM_REST = "https://zasbmqwwkecmjbebejev.supabase.co/rest/v1"
REAL_URL = "https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events"
BLOCK_URL = "http://127.0.0.1:1/blocked"


def load_dotenv() -> dict:
    env = {}
    p = ROOT / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
            os.environ.setdefault(k.strip(), v.strip().strip('"'))
    return env


def tok() -> str:
    return os.environ.get("API_TOKEN") or os.environ.get("DEVICE_TOKEN") or ""


def h() -> dict:
    return {"X-API-Token": tok()}


def db():
    return sqlite3.connect(str(ROOT / "data/dulino_edge.db"))


def save(name: str, obj):
    (OUT / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def kill_edge():
    ps = (
        "$ls=Get-NetTCPConnection -LocalPort 8000 -State Listen -EA SilentlyContinue; "
        "foreach($l in $ls){ Stop-Process -Id $l.OwningProcess -Force -EA SilentlyContinue }"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
    time.sleep(2)


def boot_edge(extra_env: dict):
    env = os.environ.copy()
    # load dotenv into env
    for k, v in load_dotenv().items():
        env.setdefault(k, v)
    env.update(extra_env)
    env["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"
    env["MODULE_LXP_MODE"] = "simulator"
    env["CLOUD_SCHOOL_ID"] = "44444444-4444-4444-4444-444444444444"
    env["CLOUD_ORGANIZATION_ID"] = "11111111-1111-1111-1111-111111111111"
    # start uvicorn detached
    log = OUT / "edge_boot.log"
    f = open(log, "a", encoding="utf-8")
    f.write(f"\n--- boot {datetime.now(timezone.utc).isoformat()} url={env.get('LXP_SIM_ATTENDANCE_URL')} ---\n")
    f.flush()
    proc = subprocess.Popen(
        [str(ROOT / "venv/Scripts/python.exe"), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT),
        env=env,
        stdout=f,
        stderr=subprocess.STDOUT,
    )
    # wait health
    for _ in range(60):
        try:
            r = httpx.get(f"{EDGE}/health", timeout=2)
            if r.status_code == 200:
                return proc.pid
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError("edge boot timeout")


def wait_health():
    for _ in range(40):
        try:
            return httpx.get(f"{EDGE}/health", timeout=3).json()
        except Exception:
            time.sleep(1)
    return None


def checkins(n=20):
    c = db()
    rows = c.execute(
        "select event_id,status,payload_json,created_at from events where event_type='attendance_checkin' order by id desc limit ?",
        (n,),
    ).fetchall()
    c.close()
    return rows


def lxps(n=30):
    c = db()
    rows = c.execute(
        "select event_id,status,retries,payload_json,sent_at,last_error,created_at from events where event_type='lxp_attendance_event' order by id desc limit ?",
        (n,),
    ).fetchall()
    c.close()
    return rows


def rest_headers():
    anon = os.environ.get("LXP_SIM_ANON_KEY", "")
    return {"apikey": anon, "Authorization": f"Bearer {anon}"}


def query_sim(eid: str):
    r = httpx.get(
        f"{SIM_REST}/attendance_records",
        params={"source_event_id": f"eq.{eid}", "select": "*"},
        headers=rest_headers(),
        timeout=30,
    )
    rows = r.json() if r.status_code == 200 else r.text[:400]
    return {"http": r.status_code, "rows": rows, "count": len(rows) if isinstance(rows, list) else None}


def main():
    load_dotenv()
    ready = json.loads((OUT / "05_ready_for_offline.json").read_text(encoding="utf-8"))
    session_before = ready["session_id"]
    report = {
        "method": "temporary LXP_SIM_ATTENDANCE_URL override (firewall denied)",
        "previous_url": REAL_URL,
        "temporary_url": BLOCK_URL,
        "restore_url": REAL_URL,
        "session_before_restart": session_before,
        "firewall": json.loads((OUT / "06_offline_block_attempt.json").read_text(encoding="utf-8-sig")),
    }

    # Snapshot queue before offline boot
    report["queue_before_offline_boot"] = {
        "lxp": [
            {"event_id": r[0], "status": r[1], "retries": r[2]} for r in lxps(8)
        ]
    }

    print("RESTART Edge with BLOCKED Simulator URL...")
    kill_edge()
    pid = boot_edge({"LXP_SIM_ATTENDANCE_URL": BLOCK_URL, "MODULE_LXP_MODE": "simulator"})
    health = wait_health()
    st = httpx.get(f"{EDGE}/api/v1/live/status", headers=h(), timeout=10).json()
    session_after = (st.get("session") or {}).get("session_id")
    report["offline_boot"] = {
        "pid": pid,
        "health": {"cameras_online": health.get("cameras_online") if health else None, "ok": bool(health)},
        "lxp_mode": (st.get("modules") or {}).get("lxp"),
        "session_id": session_after,
        "same_session_resumed": session_after == session_before,
        "present": (st.get("kpis") or {}).get("present"),
    }
    save("07_offline_boot.json", report["offline_boot"])
    print("session resume", session_after, "same?", session_after == session_before)

    # Dedup de presença: mesmo session_id não emite novo attendance_checkin para p01.
    # Para o teste offline precisamos de UMA sessão NOVA com Simulator bloqueado.
    print("FORCE new session under blocked Simulator URL (presence dedup)...")
    if session_after:
        httpx.post(f"{EDGE}/sessions/{session_after}/end", headers=h(), timeout=10)
        time.sleep(1)
    body = {
        "lesson_occurrence_id": "44444444-4444-4444-4444-444444444421",
        "organization_id": "11111111-1111-1111-1111-111111111111",
        "school_id": "44444444-4444-4444-4444-444444444444",
        "class_group_id": "44444444-4444-4444-4444-444444444402",
        "subject_id": "44444444-4444-4444-4444-444444444401",
        "teacher_profile_id": "994126e2-f0b7-544e-867e-0f580f256f8e",
        "room_id": "44444444-4444-4444-4444-444444444403",
        "class_group_name": "8o Ano Piloto",
        "subject_name": "Matematica",
        "teacher_name": "Professor Demo",
        "room_name": "Sala Piloto 01",
        "title": "Piloto final offline-online",
        "scheduled_start_at": datetime.now(timezone.utc).isoformat(),
        "scheduled_duration_minutes": 50,
        "external_lesson_id": "lesson-8b-math-50",
        "roster": [
            {"student_id": "44444444-4444-4444-4444-444444444411", "full_name": "Homolog Edge p01", "edge_student_key": "p01", "external_ref": "ext-stu-001"},
            {"student_id": "44444444-4444-4444-4444-444444444412", "full_name": "Homolog Edge p02", "edge_student_key": "p02", "external_ref": "ext-stu-002"},
            {"student_id": "44444444-4444-4444-4444-444444444413", "full_name": "Homolog Edge p03", "edge_student_key": "p03", "external_ref": "ext-stu-003"},
        ],
    }
    sr = httpx.post(f"{EDGE}/api/v1/sessions/start-with-context", headers=h(), json=body, timeout=20).json()
    session_after = sr.get("session_id")
    report["offline_boot"]["forced_new_session"] = session_after
    report["offline_boot"]["forced_new_status"] = sr.get("status")
    print("NEW SESSION under block", session_after)

    before_ck = {r[0] for r in checkins(300)}
    before_lxp = {r[0] for r in lxps(300)}

    print("WAITING offline physical checkin p01...")
    matched = None
    deadline = time.time() + 120
    samples = []
    while time.time() < deadline:
        st = httpx.get(f"{EDGE}/api/v1/live/status", headers=h(), timeout=10).json()
        tr = httpx.get(f"{EDGE}/api/v1/live/tracks", headers=h(), timeout=10).json()
        tids = [t.get("student_id") for t in (tr.get("tracks") or [])]
        samples.append({"present": (st.get("kpis") or {}).get("present"), "tracks": tids, "sid": (st.get("session") or {}).get("session_id")})
        for eid, status, payload, created in checkins(30):
            if eid in before_ck:
                continue
            p = json.loads(payload)
            if p.get("student_id") == "p01" and p.get("session_id") == session_after:
                matched = {"checkin_event_id": eid, "confidence": p.get("confidence"), "session_id": session_after, "created_at": created}
                break
        if matched:
            break
        time.sleep(2)

    report["offline_checkin"] = matched or {"miss": True, "samples_tail": samples[-8:]}
    save("08_offline_checkin.json", report["offline_checkin"])
    if not matched:
        # restore before exit
        print("NO offline checkin — restoring URL anyway")
        kill_edge()
        boot_edge({"LXP_SIM_ATTENDANCE_URL": REAL_URL, "MODULE_LXP_MODE": "simulator"})
        report["restored"] = True
        save("09_offline_phase.json", report)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 4

    ck = matched["checkin_event_id"]
    lxp_eid = f"lxp-att:{ck}"
    # wait until pending (and stays pending)
    pending_row = None
    for _ in range(40):
        for eid, status, retries, payload, sent_at, err, created in lxps(40):
            if eid == lxp_eid:
                pending_row = {
                    "event_id": eid,
                    "status": status,
                    "retries": retries,
                    "last_error": err,
                    "payload_safe": {
                        k: json.loads(payload).get(k)
                        for k in ("lesson_id", "student_id", "edge_student_key", "source_checkin_event_id")
                    },
                }
                break
        if pending_row:
            break
        time.sleep(1)

    # Observe still pending after a few sync cycles
    time.sleep(8)
    still = None
    for eid, status, retries, payload, sent_at, err, created in lxps(40):
        if eid == lxp_eid:
            still = {"event_id": eid, "status": status, "retries": retries, "last_error": err}
            break

    health2 = httpx.get(f"{EDGE}/health", timeout=5).json()
    st2 = httpx.get(f"{EDGE}/api/v1/live/status", headers=h(), timeout=10).json()
    report["offline_pending"] = {
        "initial": pending_row,
        "after_wait": still,
        "edge_healthy": health2.get("status") == "ok",
        "cameras_online": health2.get("cameras_online"),
        "present": (st2.get("kpis") or {}).get("present"),
        "session_id": (st2.get("session") or {}).get("session_id"),
    }
    save("09_offline_pending.json", report["offline_pending"])
    print("PENDING", still)

    # --- RESTORE ---
    print("RESTORING real Simulator URL + restart Edge...")
    kill_edge()
    boot_edge({"LXP_SIM_ATTENDANCE_URL": REAL_URL, "MODULE_LXP_MODE": "simulator"})
    health3 = wait_health()
    st3 = httpx.get(f"{EDGE}/api/v1/live/status", headers=h(), timeout=10).json()
    session_restored = (st3.get("session") or {}).get("session_id")
    report["restore"] = {
        "url": REAL_URL,
        "health_ok": bool(health3),
        "cameras_online": health3.get("cameras_online") if health3 else None,
        "session_id": session_restored,
        "same_as_offline_session": session_restored == session_after,
        "lxp": (st3.get("modules") or {}).get("lxp"),
    }
    save("10_restore.json", report["restore"])

    # Wait pending → sent
    sent_row = None
    for _ in range(60):
        for eid, status, retries, payload, sent_at, err, created in lxps(50):
            if eid == lxp_eid:
                sent_row = {"event_id": eid, "status": status, "retries": retries, "sent_at": sent_at, "last_error": err}
                if status == "sent":
                    break
        if sent_row and sent_row["status"] == "sent":
            break
        time.sleep(2)
    report["retry_result"] = sent_row
    save("11_retry_sent.json", sent_row or {})
    print("RETRY", sent_row)

    sim = query_sim(lxp_eid)
    report["simulator_after_restore"] = sim
    save("12_simulator_after_restore.json", sim)

    # Idempotency: resend same payload 2x
    raw = None
    for eid, status, retries, payload, sent_at, err, created in lxps(50):
        if eid == lxp_eid:
            raw = json.loads(payload)
            break
    idem = {"skipped": True}
    if raw:
        os.environ["MODULE_LXP_MODE"] = "simulator"
        os.environ["LXP_SIM_ATTENDANCE_URL"] = REAL_URL
        from app.config import reload_settings
        reload_settings()
        from app.integrations.attendance_lxp import LxpAttendanceClient

        client = LxpAttendanceClient()

        async def twice():
            a = await client.send_attendance_event(raw)
            b = await client.send_attendance_event(raw)
            return a, b

        a, b = asyncio.get_event_loop().run_until_complete(twice())
        sim2 = query_sim(lxp_eid)
        idem = {"send_a": a, "send_b": b, "row_count": sim2.get("count"), "sim": sim2}
    report["idempotency"] = idem
    save("13_idempotency.json", idem)

    report["ids"] = {
        "session_online": session_before,
        "session_offline": session_after,
        "session_after_restore": session_restored,
        "checkin_offline": ck,
        "event_id_offline": lxp_eid,
        "attendance_id": (sim.get("rows") or [{}])[0].get("id") if isinstance(sim.get("rows"), list) and sim.get("rows") else None,
    }
    save("14_offline_online_phase.json", report)
    print(json.dumps({"ids": report["ids"], "pending": still, "sent": sent_row, "sim_count": sim.get("count"), "idem": idem}, indent=2, ensure_ascii=False))
    return 0 if (still and still.get("status") == "pending" and sent_row and sent_row.get("status") == "sent" and sim.get("count") == 1) else 5


if __name__ == "__main__":
    raise SystemExit(main())
