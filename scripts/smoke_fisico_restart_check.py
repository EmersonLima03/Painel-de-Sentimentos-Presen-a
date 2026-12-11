"""Restart smoke — session continuity + outbox peek. Sem alterar TRI."""
from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "tri_live_monitor" / "output" / "_observe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"


def main() -> None:
    pre = httpx.get(f"{BASE}/api/v1/live/status", timeout=15).json()
    pre_sid = (pre.get("session") or {}).get("session_id")

    con = sqlite3.connect(str(ROOT / "data" / "dulino_edge.db"))
    pending = con.execute(
        "select event_id, event_type, status from events "
        "where status='pending' and (event_id like ? or payload_json like ?) limit 30",
        (f"%{pre_sid}%", f"%{pre_sid}%"),
    ).fetchall()
    sent = con.execute(
        "select count(*) from events where status='sent' and (event_id like ? or payload_json like ?)",
        (f"%{pre_sid}%", f"%{pre_sid}%"),
    ).fetchone()[0]
    recent = con.execute(
        "select event_id, event_type, status from events "
        "where event_type in ('session_event_upsert','session_report_snapshot','class_session_upsert') "
        "or event_id like 'evt:%' or event_id like 'session:%' "
        "order by id desc limit 20"
    ).fetchall()
    con.close()

    out = subprocess.check_output("netstat -ano", shell=True, text=True, errors="ignore")
    pids = {line.split()[-1] for line in out.splitlines() if ":8000" in line and "LISTENING" in line}
    for pid in pids:
        subprocess.run(["taskkill", "/PID", pid, "/F"], capture_output=True)
    time.sleep(2)

    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"
    os.environ["RUNTIME_MODE"] = "rtsp"
    os.environ["ENABLE_DEBUG_SNAPSHOT"] = "1"
    log = OUT / "uvicorn_smoke_restart.log"
    proc = subprocess.Popen(
        ["python", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=str(ROOT),
        stdout=open(log, "w", encoding="utf-8"),
        stderr=subprocess.STDOUT,
    )
    for _ in range(45):
        try:
            if httpx.get(f"{BASE}/health", timeout=2).status_code == 200:
                break
        except Exception:
            time.sleep(1)

    post_sid = None
    for _ in range(40):
        try:
            live = httpx.get(f"{BASE}/api/v1/live/status", timeout=5).json()
            post_sid = (live.get("session") or {}).get("session_id")
            if post_sid:
                break
        except Exception:
            pass
        time.sleep(1)

    rep = {
        "at": datetime.now(timezone.utc).isoformat(),
        "pre_sid": pre_sid,
        "post_sid": post_sid,
        "same_session_preserved": bool(pre_sid) and pre_sid == post_sid,
        "outbox_pending_for_session": [
            {"event_id": a, "type": b, "status": c} for a, b, c in pending
        ],
        "sent_count_for_session": sent,
        "recent_sessionish_events": [
            {"event_id": a, "type": b, "status": c} for a, b, c in recent
        ],
        "uvicorn_pid": proc.pid,
    }
    (OUT / "restart_and_outbox.json").write_text(
        json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
