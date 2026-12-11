"""Probe ambiente smoke físico — UTF-8, sem alterar TRI."""
from __future__ import annotations

import json
from pathlib import Path

import httpx

OUT = Path("experiments/tri_live_monitor/output/_observe")
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"


def main() -> None:
    out: dict = {}
    for p in [
        "/health",
        "/cameras/devices",
        "/api/v1/live/status",
        "/api/v1/live/classroom-summary",
        "/api/v1/live/tracks",
        "/api/v1/live/debug-snapshot",
        "/api/v1/sessions",
    ]:
        try:
            r = httpx.get(BASE + p, timeout=25)
            body = r.json() if "json" in (r.headers.get("content-type") or "") else r.text[:300]
            out[p] = {"http": r.status_code, "body": body}
        except Exception as e:
            out[p] = {"err": str(e)}

    (OUT / "env_probe.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    h = (out.get("/health") or {}).get("body") or {}
    live = (out.get("/api/v1/live/status") or {}).get("body") or {}
    snap = (out.get("/api/v1/live/debug-snapshot") or {}).get("body") or {}
    cams = ((out.get("/cameras/devices") or {}).get("body") or {}).get("devices") or []

    summary = {
        "health": h.get("status"),
        "cameras_online": h.get("cameras_online"),
        "simulation_mode": h.get("simulation_mode"),
        "runtime_mode": live.get("runtime_mode"),
        "camera_status": live.get("camera_status") or snap.get("camera_status"),
        "session_id": (live.get("session") or {}).get("session_id"),
        "snap_camera_id": snap.get("camera_id"),
        "snap_signal": snap.get("camera_signal"),
        "visible_people": snap.get("visible_people"),
        "n_tracks": len(snap.get("tracks") or []),
        "phones": snap.get("phones"),
        "devices": [
            {
                "index": d.get("index"),
                "opened": d.get("opened"),
                "frame_ok": d.get("frame_ok"),
                "w": d.get("width"),
                "h": d.get("height"),
                "brightness": d.get("mean_brightness"),
            }
            for d in cams
        ],
    }
    (OUT / "env_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
