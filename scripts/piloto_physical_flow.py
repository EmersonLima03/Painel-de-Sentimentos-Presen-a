"""Validacao fisica piloto: camera -> checkin -> LXP Simulator.

Nao altera TRI. Usa MODULE_LXP_MODE=simulator ja ativo no Edge.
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
EDGE = os.environ.get("EDGE_URL", "http://127.0.0.1:8000")
DB = ROOT / "data" / "dulino_edge.db"
OUT = ROOT / "experiments" / "smoke_e2e_sentimentos" / "piloto"
OUT.mkdir(parents=True, exist_ok=True)


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.strip().startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"'))


def token() -> str:
    return os.environ.get("API_TOKEN") or os.environ.get("DEVICE_TOKEN") or ""


def headers() -> dict:
    return {"X-API-Token": token()}


def outbox_lxp(limit: int = 20):
    con = sqlite3.connect(str(DB))
    rows = con.execute(
        """
        select event_id, status, retries, payload_json, sent_at, last_error
        from events
        where event_type = 'lxp_attendance_event'
        order by id desc limit ?
        """,
        (limit,),
    ).fetchall()
    con.close()
    return rows


def recent_checkins(limit: int = 10):
    con = sqlite3.connect(str(DB))
    rows = con.execute(
        """
        select event_id, status, payload_json, created_at
        from events
        where event_type = 'attendance_checkin'
        order by id desc limit ?
        """,
        (limit,),
    ).fetchall()
    con.close()
    return rows


def main() -> int:
    _load_dotenv()
    report: dict = {"started_at": datetime.now(timezone.utc).isoformat(), "steps": []}

    with httpx.Client(timeout=20.0) as client:
        health = client.get(f"{EDGE}/health").json()
        status = client.get(f"{EDGE}/api/v1/live/status", headers=headers()).json()
        report["health"] = {
            "cameras_online": health.get("cameras_online"),
            "supabase_enabled": health.get("supabase_enabled"),
        }
        report["modules_lxp"] = (status.get("modules") or {}).get("lxp")
        report["pre_session_id"] = (status.get("session") or {}).get("session_id")

        if report["modules_lxp"] != "simulator":
            report["blocker"] = "modules.lxp != simulator"
            (OUT / "PHYSICAL_FLOW.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 2

        # Start aula piloto com mapa explicito p01->ext-stu-001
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
            "title": "Piloto MVP Matematica",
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
            "student_map": {
                "p01": "ext-stu-001",
                "p02": "ext-stu-002",
                "p03": "ext-stu-003",
            },
        }

        # Se houver sessao ativa de outra ocorrencia, tentar end
        sid = report["pre_session_id"]
        if sid:
            end = client.post(
                f"{EDGE}/sessions/{sid}/end", headers=headers()
            )
            report["steps"].append({"end_prev": end.status_code, "body": end.text[:300]})

        start = client.post(
            f"{EDGE}/api/v1/sessions/start-with-context",
            headers=headers(),
            json=body,
        )
        report["start"] = {"status": start.status_code, "body": start.json() if start.headers.get("content-type","").startswith("application/json") else start.text[:500]}
        if start.status_code >= 400:
            (OUT / "PHYSICAL_FLOW.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 3

        start_j = start.json()
        session_id = start_j.get("session_id") or start_j.get("active_session_id")
        report["session_id"] = session_id

        before_lxp = {r[0] for r in outbox_lxp(50)}
        before_ck = {r[0] for r in recent_checkins(50)}

        # Aguarda pessoa na camera (ate 90s)
        deadline = time.time() + 90
        matched = None
        while time.time() < deadline:
            st = client.get(f"{EDGE}/api/v1/live/status", headers=headers()).json()
            tracks = client.get(f"{EDGE}/api/v1/live/tracks", headers=headers()).json()
            tids = [t.get("student_id") for t in (tracks.get("tracks") or [])]
            report["last_live"] = {
                "present": (st.get("kpis") or {}).get("present"),
                "visible": (st.get("kpis") or {}).get("visible"),
                "tracks": tids,
                "lesson": (st.get("lesson_context") or {}).get("class_group_name"),
                "student_map": (st.get("lesson_context") or {}).get("student_map"),
            }
            # novos checkins
            for eid, status, payload, created in recent_checkins(20):
                if eid in before_ck:
                    continue
                try:
                    p = json.loads(payload)
                except Exception:
                    p = {}
                if p.get("student_id") and not str(p.get("student_id")).startswith("anon"):
                    matched = {
                        "checkin_event_id": eid,
                        "edge_student_key": p.get("student_id"),
                        "session_id": p.get("session_id") or session_id,
                        "status": status,
                    }
                    break
            if matched:
                break
            time.sleep(2)

        report["checkin"] = matched
        if not matched:
            report["result"] = "NÃO OBSERVADO — nenhum attendance_checkin identificado em 90s"
            (OUT / "PHYSICAL_FLOW.json").write_text(
                json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            print(json.dumps(report, indent=2, ensure_ascii=False))
            return 4

        # Espera enqueue LXP + sync
        lxp_row = None
        for _ in range(30):
            for eid, status, retries, payload, sent_at, err in outbox_lxp(30):
                if eid in before_lxp:
                    continue
                try:
                    p = json.loads(payload)
                except Exception:
                    p = {}
                if p.get("source_checkin_event_id") == matched["checkin_event_id"] or p.get(
                    "edge_student_key"
                ) == matched["edge_student_key"]:
                    lxp_row = {
                        "event_id": eid,
                        "status": status,
                        "retries": retries,
                        "sent_at": sent_at,
                        "last_error": err,
                        "payload": p,
                    }
                    break
            if lxp_row and lxp_row["status"] == "sent":
                break
            time.sleep(2)

        report["lxp_outbox"] = lxp_row

        # Idempotencia: reenviar mesmo event_id via cliente HTTP (se payload disponivel)
        idem = {"skipped": True}
        if lxp_row and lxp_row.get("payload"):
            url = os.environ.get(
                "LXP_SIM_ATTENDANCE_URL",
                "https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events",
            )
            tok = os.environ.get("LXP_SIM_INTEGRATION_TOKEN", "homolog-lxp-sim-token-v1")
            anon = os.environ.get("LXP_SIM_ANON_KEY", "")
            p = lxp_row["payload"]
            body_lxp = {
                "event_id": p.get("event_id"),
                "lesson_id": p.get("lesson_id"),
                "student_id": p.get("student_id"),
                "attendance": p.get("attendance", "present"),
                "occurred_at": p.get("occurred_at"),
                "source": "sentimentos",
                "contract_version": p.get("contract_version", "attendance.events.v1"),
            }
            hdr = {"Content-Type": "application/json", "X-Integration-Token": tok}
            if anon:
                hdr["apikey"] = anon
                hdr["Authorization"] = f"Bearer {anon}"
            r1 = client.post(url, json=body_lxp, headers=hdr)
            r2 = client.post(url, json=body_lxp, headers=hdr)
            idem = {
                "skipped": False,
                "first": {"status": r1.status_code, "body": r1.text[:400]},
                "second": {"status": r2.status_code, "body": r2.text[:400]},
                "same_event_id": body_lxp["event_id"],
            }
        report["idempotency_replay"] = idem
        report["ended_at"] = datetime.now(timezone.utc).isoformat()
        report["result"] = "PASS" if (lxp_row and lxp_row.get("status") == "sent") else "PARTIAL"

        (OUT / "PHYSICAL_FLOW.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0 if report["result"] == "PASS" else 5


if __name__ == "__main__":
    raise SystemExit(main())
