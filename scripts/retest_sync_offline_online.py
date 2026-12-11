"""Reteste limpo: offline pending → online sync → IDs Edge=Cloud (sem queimar retries)."""
from __future__ import annotations

import asyncio
import json
import os
import shutil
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
    data.update(os.environ)
    if not data.get("SUPABASE_URL"):
        data["SUPABASE_URL"] = data.get("VITE_SUPABASE_URL", "https://rmiaadljzxyehwyuhhgd.supabase.co")
    if not data.get("SUPABASE_ANON_KEY"):
        data["SUPABASE_ANON_KEY"] = data.get("VITE_SUPABASE_ANON_KEY", "")
    return data


def login(env, email, password):
    r = httpx.post(
        f"{env['SUPABASE_URL']}/auth/v1/token?grant_type=password",
        headers={"apikey": env["SUPABASE_ANON_KEY"], "Content-Type": "application/json"},
        json={"email": email, "password": password},
        timeout=30,
    )
    return r.json().get("access_token") if r.status_code == 200 else None


def rest(env, token, path):
    r = httpx.get(
        f"{env['SUPABASE_URL']}/rest/v1/{path}",
        headers={
            "apikey": env["SUPABASE_ANON_KEY"],
            "Authorization": f"Bearer {token}",
        },
        timeout=30,
    )
    try:
        return r.status_code, r.json()
    except Exception:
        return r.status_code, r.text[:200]


def main():
    env = load_env()
    for k in ("DEVICE_TOKEN", "SUPABASE_ANON_KEY", "CLOUD_ORGANIZATION_ID", "CLOUD_SCHOOL_ID", "DEVICE_ID", "SUPABASE_INGEST_URL", "SUPABASE_URL"):
        if env.get(k):
            os.environ[k] = env[k]

    src = ROOT / "data" / "dulino_edge.db"
    copy = OUT / "edge_sync_retest.db"
    if copy.exists():
        copy.unlink()
    shutil.copy2(src, copy)
    os.environ["SQLITE_PATH"] = str(copy)

    from app.config import reload_settings
    from app.db.init_db import close_session, get_session, reset_db_singleton
    from app.db.repo import EventRepository
    from app.services.session_persistence import (
        enqueue_class_session_upsert,
        enqueue_report_snapshot,
        enqueue_session_event_upsert,
    )
    from app.sync.client import SupabaseClient
    from app.sync.worker import SyncWorker

    reset_db_singleton()
    reload_settings()

    session_id = str(uuid.uuid4())
    event_id = str(uuid.uuid4())
    tag = uuid.uuid4().hex[:6]
    t0 = time.time()

    # 1) Enqueue while "offline" — do NOT run worker yet
    bad_url = "https://127.0.0.1:9/functions/v1/ingest-events"
    real_url = env.get("SUPABASE_INGEST_URL") or os.environ.get("SUPABASE_INGEST_URL", "")
    os.environ["SUPABASE_INGEST_URL"] = bad_url
    reload_settings()

    enqueue_class_session_upsert(
        session_id=session_id,
        status="active",
        started_at=t0,
        title=f"E2E Sync Retest {tag}",
    )
    enqueue_session_event_upsert(
        {
            "event_id": event_id,
            "session_id": session_id,
            "event_type": "phone_use",
            "started_at": t0,
            "payload": {"e2e": True, "tag": tag},
        },
        lifecycle="open",
    )
    enqueue_report_snapshot(session_id=session_id, report={"e2e": True, "tag": tag}, captured_at=t0 + 1)

    s = get_session()
    try:
        pending_offline = EventRepository(s).get_outbox_lane_stats()
    finally:
        close_session(s)

    # Simulate one failed attempt WITHOUT burning all retries: use high retry_attempts, Force FailClient once
    class FailOnce:
        def __init__(self):
            self.n = 0

        async def send_event(self, payload):
            self.n += 1
            return False

    w = SyncWorker(client=FailOnce())
    w.retry_backoff = 0
    w.retry_attempts = 5  # leave room
    w.batch_size = 20
    asyncio.run(w.sync_batch())

    s = get_session()
    try:
        after_fail = EventRepository(s).get_outbox_lane_stats()
        # check product rows still pending
        rows = s.execute(
            __import__("sqlalchemy").text(
                "SELECT event_id, status, retries FROM events WHERE event_id LIKE :p OR event_id LIKE :e OR event_id LIKE :s ORDER BY created_at"
            ),
            {"p": f"%{session_id}%", "e": f"%{event_id}%", "s": f"snap:{session_id}%"},
        ).fetchall()
        row_info = [{"event_id": r[0], "status": r[1], "retries": r[2]} for r in rows]
    finally:
        close_session(s)

    # 2) Restore network and sync
    os.environ["SUPABASE_INGEST_URL"] = real_url
    reload_settings()
    reset_db_singleton()

    live = SupabaseClient()
    sent = {"n": 0}

    class Counting:
        async def send_event(self, payload):
            ok = await live.send_event(payload)
            if ok:
                sent["n"] += 1
            return ok

    w2 = SyncWorker(client=Counting())
    w2.retry_backoff = 0
    w2.batch_size = 20
    w2.retry_attempts = 5
    for _ in range(8):
        asyncio.run(w2.sync_batch())
        time.sleep(0.2)

    g = login(env, env["SMOKE_GESTOR_EMAIL"], env["SMOKE_GESTOR_PASSWORD"])
    code_s, sess = rest(env, g, f"class_sessions?id=eq.{session_id}&select=id,title,status,school_id")
    code_e, evs = rest(env, g, f"session_events?id=eq.{event_id}&select=id,session_id,event_type")
    code_r, snaps = rest(
        env, g, f"session_report_snapshots?session_id=eq.{session_id}&select=id,session_id,is_final"
    )

    report = {
        "at": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "event_id": event_id,
        "pending_offline": pending_offline,
        "after_fail_attempt": after_fail,
        "outbox_rows": row_info,
        "sent_count": sent["n"],
        "cloud_session": {"http": code_s, "rows": sess},
        "cloud_event": {"http": code_e, "rows": evs},
        "cloud_snaps": {"http": code_r, "rows": snaps},
        "parity_session": isinstance(sess, list) and len(sess) == 1 and sess[0].get("id") == session_id,
        "parity_event": isinstance(evs, list) and len(evs) == 1 and evs[0].get("id") == event_id,
    }
    (OUT / "sync_retest.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
