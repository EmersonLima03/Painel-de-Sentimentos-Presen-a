"""Normaliza school_id legado ('1', piloto 4444…) → escola E2E real nos payloads product."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB = Path(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\_facial_enroll_prod\data\dulino_edge.db")
NEW = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1"
BAD = {"1", "44444444-4444-4444-4444-444444444444", "22222222-2222-2222-2222-222222222222"}
TYPES = (
    "class_session_upsert",
    "session_event_upsert",
    "session_report_snapshot",
    "device_heartbeat",
)


def rewrite(obj) -> bool:
    changed = False
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k in ("school_id", "cloud_school_id") and str(v) in BAD:
                obj[k] = NEW
                changed = True
            elif isinstance(v, (dict, list)) and rewrite(v):
                changed = True
    elif isinstance(obj, list):
        for i in obj:
            if rewrite(i):
                changed = True
    return changed


def main() -> None:
    con = sqlite3.connect(DB)
    rows = con.execute(
        "select id, payload_json from events where status in ('pending','failed') "
        "and event_type in (?,?,?,?)",
        TYPES,
    ).fetchall()
    n = 0
    for eid, payload_json in rows:
        try:
            payload = json.loads(payload_json)
        except Exception:
            continue
        if rewrite(payload):
            con.execute(
                "update events set payload_json=?, status='pending', retries=0, last_error=null where id=?",
                (json.dumps(payload, ensure_ascii=False), eid),
            )
            n += 1
    con.commit()
    print("patched", n, "of", len(rows))
    con.close()


if __name__ == "__main__":
    main()
