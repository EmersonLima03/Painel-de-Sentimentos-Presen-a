#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TRI Live Monitor (experimental, READ-ONLY).

Proxy GET → http://127.0.0.1:8000/api/v1/live/debug-snapshot
NÃO altera produto. NÃO escreve no banco. NÃO chama APIs de mutação.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
OUTPUT = ROOT / "output"
OUTPUT.mkdir(parents=True, exist_ok=True)

PRODUCT_BASE = os.environ.get("TRI_LIVE_PRODUCT_BASE", "http://127.0.0.1:8000").rstrip("/")
SNAPSHOT_URL = f"{PRODUCT_BASE}/api/v1/live/debug-snapshot"
# Mesmo FPS do /debug/vision (só visualização; não altera analytics do produto).
MJPEG_URL = f"{PRODUCT_BASE}/debug/mjpeg?camera_id=cam-web&overlay=1&fps=15"
API_TOKEN = (os.environ.get("API_AUTH_TOKEN") or os.environ.get("TRI_LIVE_API_TOKEN") or "").strip()
HOST = "127.0.0.1"
PORT = int(os.environ.get("TRI_LIVE_MONITOR_PORT", "8766"))
FETCH_TIMEOUT_S = float(os.environ.get("TRI_LIVE_FETCH_TIMEOUT", "0.7"))

from fastapi import Body, FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="TRI Live Monitor (experimental)", docs_url=None, redoc_url=None)
app.mount("/static", StaticFiles(directory=str(STATIC)), name="static")


def _auth_headers() -> Dict[str, str]:
    headers = {"Accept": "application/json"}
    if API_TOKEN:
        headers["X-API-Token"] = API_TOKEN
    return headers


def _with_token(url: str) -> str:
    if not API_TOKEN:
        return url
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}api_token={urllib.parse.quote(API_TOKEN)}"


def _fetch_snapshot() -> Dict[str, Any]:
    req = urllib.request.Request(_with_token(SNAPSHOT_URL), headers=_auth_headers(), method="GET")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=FETCH_TIMEOUT_S) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw) if raw else {}
            return {
                "ok": True,
                "status": resp.status,
                "data": data,
                "latency_ms": int((time.perf_counter() - t0) * 1000),
            }
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        return {
            "ok": False,
            "status": e.code,
            "error": f"HTTP {e.code}",
            "detail": body[:500],
            "data": None,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "product_url": SNAPSHOT_URL,
        }
    except Exception as e:
        return {
            "ok": False,
            "status": None,
            "error": "PRODUTO OFFLINE / snapshot indisponível",
            "detail": str(e),
            "data": None,
            "latency_ms": int((time.perf_counter() - t0) * 1000),
            "product_url": SNAPSHOT_URL,
        }


def _probe_product() -> Dict[str, Any]:
    """Probe rápido: TCP/HTTP no snapshot (sem mutação)."""
    snap = _fetch_snapshot()
    return {
        "product_base": PRODUCT_BASE,
        "snapshot_url": SNAPSHOT_URL,
        "mjpeg_url": MJPEG_URL,
        "product_online": bool(snap.get("ok")),
        "snapshot_ok": bool(snap.get("ok")),
        "error": None if snap.get("ok") else (snap.get("error") or "indisponível"),
        "detail": snap.get("detail"),
        "latency_ms": snap.get("latency_ms"),
        "status": snap.get("status"),
    }


@app.get("/")
async def index():
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "scope": "experiments/tri_live_monitor",
        "product_modified": False,
        "mode": "read-only",
        "snapshot_url": SNAPSHOT_URL,
        "mjpeg_url": MJPEG_URL,
    }


@app.get("/api/product_status")
async def product_status():
    result = await asyncio.to_thread(_probe_product)
    return result


@app.get("/api/snapshot")
async def snapshot_proxy():
    """Único acesso de dados ao produto: GET debug-snapshot (thread, timeout curto)."""
    result = await asyncio.to_thread(_fetch_snapshot)
    if not result.get("ok"):
        return JSONResponse(
            {
                "ok": False,
                "error": result.get("error") or "snapshot indisponível",
                "detail": result.get("detail"),
                "status": result.get("status"),
                "product_url": result.get("product_url") or SNAPSHOT_URL,
                "latency_ms": result.get("latency_ms"),
            }
        )
    return {
        "ok": True,
        "data": result["data"],
        "latency_ms": result.get("latency_ms"),
        "mjpeg_url": MJPEG_URL,
    }


@app.get("/api/checklists")
async def checklists():
    path = ROOT / "scenario_checklists.json"
    if not path.is_file():
        return {"videos": {}, "_aliases": {}}
    return json.loads(path.read_text(encoding="utf-8"))


@app.get("/api/scripts")
async def scripts():
    path = ROOT / "scripts_roteiros.json"
    if not path.is_file():
        return {"scripts": [], "_meta": {}}
    return json.loads(path.read_text(encoding="utf-8"))


def _slug(s: str) -> str:
    import re

    s = (s or "sessao").strip().replace(" ", "_")
    s = re.sub(r"[^\w\-]+", "", s, flags=re.UNICODE)
    return (s or "sessao")[:60]


@app.post("/api/export")
async def export_session(payload: Dict[str, Any] = Body(...)):
    """Grava só em experiments/tri_live_monitor/output/."""
    import csv
    from datetime import datetime, timezone

    fmt = str(payload.get("format") or "json").lower()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if fmt == "csv":
        path = OUTPUT / f"live_obs_{stamp}.csv"
        rows = payload.get("timeline") or []
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["horario", "track", "categoria", "estado", "cenario"])
            scen = payload.get("scenario") or ""
            for r in rows:
                w.writerow([r.get("t"), r.get("track"), r.get("categoria"), r.get("estado"), scen])
    else:
        path = OUTPUT / f"live_obs_{stamp}.json"
        path.write_text(
            json.dumps(
                {
                    "exported_at": stamp,
                    "note": "Observação experimental read-only — sem PASSOU/FALHOU",
                    "scenario": payload.get("scenario"),
                    "started_at": payload.get("started_at"),
                    "ended_at": payload.get("ended_at"),
                    "summary": payload.get("summary"),
                    "timeline": payload.get("timeline") or [],
                    "tracks_snapshot": payload.get("tracks_snapshot"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    return {"ok": True, "path": str(path)}


@app.post("/api/export_auto")
async def export_auto(payload: Dict[str, Any] = Body(...)):
    """Exporta JSON + CSV + summary.md do teste automático."""
    import csv
    from datetime import datetime, timezone

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    slug = _slug(str(payload.get("scenario_id") or payload.get("scenario") or "auto"))
    base = f"{slug}_{stamp}"
    samples = payload.get("samples") or []
    transitions = payload.get("transitions") or []
    summary = payload.get("summary") or {}
    checklist = payload.get("checklist_compare") or {}

    json_path = OUTPUT / f"{base}.json"
    csv_path = OUTPUT / f"{base}.csv"
    md_path = OUTPUT / f"{base}_summary.md"

    json_path.write_text(
        json.dumps(
            {
                "exported_at": stamp,
                "note": "Teste automatico experimental read-only — labels OBSERVADO/NAO OBSERVADO/REVISAR",
                "mode": "TESTE_AUTOMATICO",
                "scenario_id": payload.get("scenario_id"),
                "scenario_label": payload.get("scenario"),
                "script": payload.get("script"),
                "poll_ms": payload.get("poll_ms"),
                "started_at": payload.get("started_at"),
                "ended_at": payload.get("ended_at"),
                "countdown_seconds": payload.get("countdown_seconds"),
                "samples": samples,
                "transitions": transitions,
                "summary": summary,
                "checklist_compare": checklist,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "t_local",
                "updated_at",
                "phase_id",
                "phase_action",
                "track_id",
                "student_id",
                "identity_state",
                "phone",
                "pose",
                "emotion",
                "drowsiness",
                "occlusion",
                "attention",
                "tracking",
                "presence",
                "snapshot_ok",
            ]
        )
        for s in samples:
            w.writerow(
                [
                    s.get("t_local"),
                    s.get("updated_at"),
                    s.get("phase_id"),
                    s.get("phase_action"),
                    s.get("track_id"),
                    s.get("student_id"),
                    s.get("identity_state"),
                    s.get("phone"),
                    s.get("pose"),
                    s.get("emotion"),
                    s.get("drowsiness"),
                    s.get("occlusion"),
                    s.get("attention"),
                    s.get("tracking"),
                    s.get("presence"),
                    s.get("snapshot_ok"),
                ]
            )

    lines = [
        f"# Resumo — {payload.get('scenario') or slug}",
        "",
        f"- exportado: `{stamp}`",
        f"- modo: TESTE AUTOMATICO (read-only)",
        f"- duracao_s: {summary.get('duracao_s')}",
        f"- snapshots: {summary.get('snapshots_coletados')}",
        f"- snapshots_indisponiveis: {summary.get('snapshots_indisponiveis')}",
        f"- tracks: {', '.join(summary.get('tracks_observados') or []) or '—'}",
        f"- student_ids: {', '.join(summary.get('student_ids') or []) or '—'}",
        f"- identidade inicial → final: {summary.get('identity_inicial')} → {summary.get('identity_final')}",
        f"- trocas_identidade: {summary.get('trocas_identidade')}",
        "",
        "## Estados vistos",
        f"- phone: {', '.join(summary.get('phone') or []) or '—'}",
        f"- pose: {', '.join(summary.get('pose') or []) or '—'}",
        f"- emotion: {', '.join(summary.get('emotion') or []) or '—'}",
        f"- drowsiness: {', '.join(summary.get('drowsiness') or []) or '—'}",
        f"- occlusion: {', '.join(summary.get('occlusion') or []) or '—'}",
        f"- attention: {', '.join(summary.get('attention') or []) or '—'}",
        f"- tracking: {', '.join(summary.get('tracking') or []) or '—'}",
        "",
        "## Checklist visual (experimental)",
    ]
    for row in checklist.get("items") or []:
        lines.append(f"- [{row.get('label_status')}] {row.get('bucket')}: {row.get('label')}")
    lines.extend(
        [
            "",
            "## Transicoes",
        ]
    )
    for tr in transitions[:80]:
        lines.append(
            f"- {tr.get('t_local')} · {tr.get('track')} · {tr.get('categoria')} · {tr.get('de')} → {tr.get('para')}"
        )
    lines.extend(
        [
            "",
            "Labels apenas: OBSERVADO / NAO OBSERVADO / REVISAR — sem PASSOU/FALHOU.",
            "Nao altera produto.",
        ]
    )
    md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    return {
        "ok": True,
        "paths": {"json": str(json_path), "csv": str(csv_path), "summary_md": str(md_path)},
    }


def main() -> None:
    import uvicorn

    print(f"[tri_live_monitor] http://{HOST}:{PORT}")
    print(f"[tri_live_monitor] proxy GET -> {SNAPSHOT_URL}")
    print("[tri_live_monitor] READ-ONLY · pasta experiments/tri_live_monitor only")
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")


if __name__ == "__main__":
    main()
