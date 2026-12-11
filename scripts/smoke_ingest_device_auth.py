"""Smoke mínimo: DEVICE_TOKEN autentica no ingest-events (Supabase A)."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def load_env() -> dict:
    vals = {}
    for p in (ROOT / ".env", ROOT / ".env.smoke.local"):
        if not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            vals.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return vals


def main() -> int:
    env = load_env()
    url = env["SUPABASE_INGEST_URL"]
    token = env["DEVICE_TOKEN"]
    anon = env["SUPABASE_ANON_KEY"]
    event_id = f"smoke-heartbeat:{int(time.time())}"
    payload = {
        "event_type": "device_heartbeat",
        "event_id": event_id,
        "last_seen_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "app_version": "e2e-fix-ingest",
    }
    headers = {
        "Content-Type": "application/json",
        "apikey": anon,
        "Authorization": f"Bearer {anon}",
    }
    r = httpx.post(f"{url}?token={token}", headers=headers, json=payload, timeout=20.0)
    print(json.dumps({"http": r.status_code, "body": r.json() if r.headers.get("content-type","").startswith("application/json") else r.text[:300]}, ensure_ascii=False))
    return 0 if r.status_code == 200 and (r.json() or {}).get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
