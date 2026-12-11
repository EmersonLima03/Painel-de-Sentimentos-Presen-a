"""Reabre eventos product failed/pending antigos com school errado para reenvio.

Não toca lxp_attendance_event nem biometria.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

DB = Path(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\_facial_enroll_prod\data\dulino_edge.db")
PRODUCT = (
    "class_session_upsert",
    "session_event_upsert",
    "session_report_snapshot",
    "device_heartbeat",
)


def main() -> None:
    con = sqlite3.connect(DB)
    cur = con.cursor()
    before = cur.execute(
        "select status, count(*) from events where event_type in (?,?,?,?) group by status",
        PRODUCT,
    ).fetchall()
    print("before", before)
    # Reabrir failed recentes (últimas 24h de rowid alto) — todos failed product
    n = cur.execute(
        "update events set status='pending', retries=0, last_error=null "
        "where event_type in (?,?,?,?) and status='failed'",
        PRODUCT,
    ).rowcount
    con.commit()
    after = cur.execute(
        "select status, count(*) from events where event_type in (?,?,?,?) group by status",
        PRODUCT,
    ).fetchall()
    print("reopened_failed", n)
    print("after", after)
    con.close()


if __name__ == "__main__":
    main()
