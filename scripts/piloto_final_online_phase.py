"""MVP final offline→online físico E2E — evidências em piloto/final_offline_online/.

Não altera TRI. Destino LXP = Simulator only.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/smoke_e2e_sentimentos/piloto/final_offline_online"
OUT.mkdir(parents=True, exist_ok=True)
EDGE = "http://127.0.0.1:8000"
SIM_REST = "https://zasbmqwwkecmjbebejev.supabase.co/rest/v1"
SIM_FN = "https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events"


def load_dotenv() -> None:
    p = ROOT / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))


def tok() -> str:
    return os.environ.get("API_TOKEN") or os.environ.get("DEVICE_TOKEN") or ""


def headers() -> dict:
    return {"X-API-Token": tok()}


def db() -> sqlite3.Connection:
    return sqlite3.connect(str(ROOT / "data/dulino_edge.db"))


def save(name: str, obj: dict) -> None:
    (OUT / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


def sim_headers() -> dict:
    anon = os.environ.get("LXP_SIM_ANON_KEY", "")
    h = {"Content-Type": "application/json", "X-Integration-Token": os.environ.get("LXP_SIM_INTEGRATION_TOKEN", "homolog-lxp-sim-token-v1")}
    if anon:
        h["apikey"] = anon
        h["Authorization"] = f"Bearer {anon}"
    return h


def rest_headers() -> dict:
    anon = os.environ.get("LXP_SIM_ANON_KEY", "")
    return {"apikey": anon, "Authorization": f"Bearer {anon}", "Accept": "application/json"}


def outbox_lxp(limit: int = 30):
    con = db()
    rows = con.execute(
        "select event_id, status, retries, payload_json, sent_at, last_error, created_at from events "
        "where event_type='lxp_attendance_event' order by id desc limit ?",
        (limit,),
    ).fetchall()
    con.close()
    return rows


def checkins(limit: int = 20):
    con = db()
    rows = con.execute(
        "select event_id, status, payload_json, created_at from events "
        "where event_type='attendance_checkin' order by id desc limit ?",
        (limit,),
    ).fetchall()
    con.close()
    return rows


def wait_physical_checkin(client: httpx.Client, session_id: str, before: set[str], timeout: float = 120.0) -> dict | None:
    deadline = time.time() + timeout
    samples = []
    while time.time() < deadline:
        st = client.get(f"{EDGE}/api/v1/live/status", headers=headers()).json()
        tr = client.get(f"{EDGE}/api/v1/live/tracks", headers=headers()).json()
        tids = [t.get("student_id") for t in (tr.get("tracks") or [])]
        samples.append(
            {
                "t": datetime.now(timezone.utc).isoformat(),
                "present": (st.get("kpis") or {}).get("present"),
                "tracks": tids,
            }
        )
        for eid, status, payload, created in checkins(25):
            if eid in before:
                continue
            p = json.loads(payload)
            if p.get("student_id") == "p01" and p.get("session_id") == session_id:
                return {
                    "checkin_event_id": eid,
                    "status": status,
                    "edge_student_key": p.get("student_id"),
                    "session_id": p.get("session_id"),
                    "confidence": p.get("confidence"),
                    "created_at": created,
                    "samples_tail": samples[-6:],
                }
        time.sleep(2)
    return {"miss": True, "samples_tail": samples[-10:]}


def wait_lxp(source_checkin: str, before: set[str], want_status: str | None = None, timeout: float = 90.0):
    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        for eid, status, retries, payload, sent_at, err, created in outbox_lxp(40):
            if eid in before and status != "sent":
                # allow watching previously pending
                pass
            p = json.loads(payload)
            if p.get("source_checkin_event_id") == source_checkin or eid == f"lxp-att:{source_checkin}":
                last = {
                    "event_id": eid,
                    "status": status,
                    "retries": retries,
                    "sent_at": sent_at,
                    "last_error": err,
                    "created_at": created,
                    "payload_safe": {
                        "lesson_id": p.get("lesson_id"),
                        "student_id": p.get("student_id"),
                        "edge_student_key": p.get("edge_student_key"),
                        "source_checkin_event_id": p.get("source_checkin_event_id"),
                        "attendance": p.get("attendance"),
                        "event_type": p.get("event_type"),
                    },
                }
                if want_status is None or status == want_status:
                    return last
        time.sleep(1.5)
    return last


def query_sim(event_id: str) -> dict:
    with httpx.Client(timeout=30) as c:
        r = c.get(
            f"{SIM_REST}/attendance_records",
            params={"source_event_id": f"eq.{event_id}", "select": "*"},
            headers=rest_headers(),
        )
        rows = r.json() if r.status_code == 200 else r.text[:400]
        return {"http": r.status_code, "rows": rows, "count": len(rows) if isinstance(rows, list) else None}


def start_piloto_session(client: httpx.Client) -> dict:
    st = client.get(f"{EDGE}/api/v1/live/status", headers=headers()).json()
    sid = (st.get("session") or {}).get("session_id")
    if sid:
        client.post(f"{EDGE}/sessions/{sid}/end", headers=headers())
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
            {
                "student_id": "44444444-4444-4444-4444-444444444411",
                "full_name": "Homolog Edge p01",
                "edge_student_key": "p01",
                "external_ref": "ext-stu-001",
            },
            {
                "student_id": "44444444-4444-4444-4444-444444444412",
                "full_name": "Homolog Edge p02",
                "edge_student_key": "p02",
                "external_ref": "ext-stu-002",
            },
            {
                "student_id": "44444444-4444-4444-4444-444444444413",
                "full_name": "Homolog Edge p03",
                "edge_student_key": "p03",
                "external_ref": "ext-stu-003",
            },
        ],
    }
    r = client.post(f"{EDGE}/api/v1/sessions/start-with-context", headers=headers(), json=body)
    return r.json()


def main() -> int:
    load_dotenv()
    report: dict = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "phases": {},
        "accept": {},
    }

    url = os.environ.get("LXP_SIM_ATTENDANCE_URL", "")
    mode = os.environ.get("MODULE_LXP_MODE", "")
    if "zasbmqwwkecmjbebejev" not in url or mode.lower() != "simulator":
        # live Edge may still be correct
        pass

    with httpx.Client(timeout=30) as client:
        health = client.get(f"{EDGE}/health").json()
        st = client.get(f"{EDGE}/api/v1/live/status", headers=headers()).json()
        report["phases"]["pre_live"] = {
            "cameras_online": health.get("cameras_online"),
            "lxp": (st.get("modules") or {}).get("lxp"),
            "present": (st.get("kpis") or {}).get("present"),
            "env_url_ok": "zasbmqwwkecmjbebejev" in url,
            "env_mode": mode,
            "live_mode": (st.get("modules") or {}).get("lxp"),
        }
        if health.get("cameras_online", 0) < 1:
            report["stop"] = "cameras_online < 1"
            save("FINAL_RESULTS.json", report)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 2
        if (st.get("modules") or {}).get("lxp") != "simulator":
            report["stop"] = "modules.lxp != simulator"
            save("FINAL_RESULTS.json", report)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 3

        # --- Etapa 2: start + physical checkin ---
        start = start_piloto_session(client)
        session_id = start.get("session_id")
        report["phases"]["start"] = {
            "session_id": session_id,
            "status": start.get("status"),
            "map": (start.get("context") or {}).get("student_map"),
            "external_lesson_id": (start.get("context") or {}).get("external_lesson_id"),
            "school_id": (start.get("context") or {}).get("school_id"),
        }
        print("SESSION", session_id)
        before_ck = {r[0] for r in checkins(200)}
        before_lxp = {r[0] for r in outbox_lxp(200)}

        print("WAITING physical p01 (stay in front of USB)...")
        ck = wait_physical_checkin(client, session_id, before_ck, timeout=120)
        report["phases"]["physical_online"] = ck
        save("02_physical_online_checkin.json", {"session_id": session_id, "checkin": ck})
        if not ck or ck.get("miss") or not ck.get("checkin_event_id"):
            report["stop"] = "no physical attendance_checkin"
            save("FINAL_RESULTS.json", report)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 4

        checkin_id = ck["checkin_event_id"]
        print("CHECKIN", checkin_id, "conf", ck.get("confidence"))

        # --- Etapa 3-4: outbox + online sent ---
        lxp = wait_lxp(checkin_id, before_lxp, want_status="sent", timeout=90)
        report["phases"]["outbox_online"] = lxp
        save("03_outbox_online.json", lxp or {})
        if not lxp or lxp.get("status") != "sent":
            report["stop"] = "lxp not sent online"
            save("FINAL_RESULTS.json", report)
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 5

        event_id = lxp["event_id"]
        sim1 = query_sim(event_id)
        report["phases"]["simulator_online"] = sim1
        save("04_simulator_online.json", sim1)
        print("SIM online", sim1.get("count"), event_id)

        # Marker file for offline phase (PowerShell will block firewall then we continue via second script)
        marker = {
            "session_id": session_id,
            "checkin_event_id_online": checkin_id,
            "event_id_online": event_id,
            "before_lxp": list(before_lxp | {event_id}),
            "ready_for_offline": True,
        }
        save("05_ready_for_offline.json", marker)
        print("READY_FOR_OFFLINE")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
