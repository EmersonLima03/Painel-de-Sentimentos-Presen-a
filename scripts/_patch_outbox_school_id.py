"""Alinha school_id nos payloads product pendentes para a escola E2E real."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB = Path(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\_facial_enroll_prod\data\dulino_edge.db")
OLD = "44444444-4444-4444-4444-444444444444"
NEW = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1"
TYPES = (
    "class_session_upsert",
    "session_event_upsert",
    "session_report_snapshot",
    "device_heartbeat",
)


def rewrite(obj):
    changed = False
    if isinstance(obj, dict):
        for k, v in list(obj.items()):
            if k in ("school_id", "cloud_school_id") and v == OLD:
                obj[k] = NEW
                changed = True
            elif isinstance(v, (dict, list)):
                if rewrite(v):
                    changed = True
    elif isinstance(obj, list):
        for i in obj:
            if rewrite(i):
                changed = True
    return changed


def main() -> None:
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    rows = con.execute(
        "select id, event_id, payload_json from events "
        "where status='pending' and event_type in (?,?,?,?)",
        TYPES,
    ).fetchall()
    n = 0
    for r in rows:
        try:
            payload = json.loads(r["payload_json"])
        except Exception:
            continue
        if rewrite(payload):
            con.execute(
                "update events set payload_json=?, retries=0, last_error=null where id=?",
                (json.dumps(payload, ensure_ascii=False), r["id"]),
            )
            n += 1
    con.commit()
    print("patched_payloads", n, "of", len(rows))
    con.close()


if __name__ == "__main__":
    main()
