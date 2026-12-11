#!/usr/bin/env python3
"""POC isolado: write/read txt + sqlite + npy + jpg sobre R2 FUSE.

SEM biometria real. SEM enrollment M2. SEM secrets no output.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

KNOWN_TEXT = "m2-r2-fuse-probe-v1-known-content"


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _ms() -> int:
    return int(time.time() * 1000)


def run_write(root: Path) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    report: dict = {"phase": "write", "ok": True, "artifacts": {}, "timings_ms": {}, "errors": []}

    # 1) txt
    t0 = _ms()
    txt_path = root / "test.txt"
    txt_path.write_text(KNOWN_TEXT, encoding="utf-8")
    # force flush to underlying FS
    with open(txt_path, "rb") as f:
        f.flush()
        os.fsync(f.fileno())
    report["timings_ms"]["txt_write"] = _ms() - t0
    report["artifacts"]["test.txt"] = {
        "bytes": txt_path.stat().st_size,
        "sha256": _sha256(txt_path.read_bytes()),
    }

    # 2) sqlite
    t0 = _ms()
    db_path = root / "test.db"
    if db_path.exists():
        db_path.unlink()
    con = sqlite3.connect(str(db_path), timeout=30)
    try:
        con.execute("PRAGMA journal_mode=DELETE;")
        con.execute("CREATE TABLE IF NOT EXISTS probe (id INTEGER PRIMARY KEY, payload TEXT NOT NULL);")
        con.execute("INSERT INTO probe(payload) VALUES (?)", (KNOWN_TEXT,))
        con.commit()
        row = con.execute("SELECT payload FROM probe WHERE id=1").fetchone()
        assert row and row[0] == KNOWN_TEXT
    finally:
        con.close()
    report["timings_ms"]["sqlite_write"] = _ms() - t0
    report["artifacts"]["test.db"] = {
        "bytes": db_path.stat().st_size,
        "sha256": _sha256(db_path.read_bytes()),
    }

    # 3) tiny npy (NÃO embedding real)
    t0 = _ms()
    import numpy as np

    npy_path = root / "test.npy"
    arr = np.arange(16, dtype=np.float32)
    np.save(str(npy_path), arr)
    report["timings_ms"]["npy_write"] = _ms() - t0
    report["artifacts"]["test.npy"] = {
        "bytes": npy_path.stat().st_size,
        "sha256": _sha256(npy_path.read_bytes()),
        "shape": list(arr.shape),
        "dtype": str(arr.dtype),
    }

    # 4) tiny jpg (NÃO crop real)
    t0 = _ms()
    from PIL import Image

    jpg_path = root / "test.jpg"
    img = Image.new("RGB", (8, 8), color=(10, 20, 30))
    img.save(str(jpg_path), format="JPEG", quality=85)
    report["timings_ms"]["jpg_write"] = _ms() - t0
    report["artifacts"]["test.jpg"] = {
        "bytes": jpg_path.stat().st_size,
        "sha256": _sha256(jpg_path.read_bytes()),
    }

    meta = root / "write_meta.json"
    meta.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def run_verify(root: Path) -> dict:
    report: dict = {"phase": "verify", "ok": True, "checks": {}, "timings_ms": {}, "errors": []}
    meta_path = root / "write_meta.json"
    if not meta_path.is_file():
        report["ok"] = False
        report["errors"].append("write_meta.json ausente — write phase nao persistiu")
        return report
    expected = json.loads(meta_path.read_text(encoding="utf-8"))

    # txt
    t0 = _ms()
    txt_path = root / "test.txt"
    try:
        body = txt_path.read_text(encoding="utf-8")
        h = _sha256(txt_path.read_bytes())
        ok = body == KNOWN_TEXT and h == expected["artifacts"]["test.txt"]["sha256"]
        report["checks"]["test.txt"] = {"ok": ok, "sha256": h}
        if not ok:
            report["ok"] = False
    except Exception as e:
        report["ok"] = False
        report["checks"]["test.txt"] = {"ok": False, "error": str(e)}
    report["timings_ms"]["txt_read"] = _ms() - t0

    # sqlite
    t0 = _ms()
    db_path = root / "test.db"
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=30)
        row = con.execute("SELECT payload FROM probe WHERE id=1").fetchone()
        con.close()
        h = _sha256(db_path.read_bytes())
        ok = bool(row) and row[0] == KNOWN_TEXT
        report["checks"]["test.db"] = {"ok": ok, "sha256": h, "payload_match": ok}
        if not ok:
            report["ok"] = False
    except Exception as e:
        report["ok"] = False
        report["checks"]["test.db"] = {"ok": False, "error": str(e)}
    report["timings_ms"]["sqlite_read"] = _ms() - t0

    # npy
    t0 = _ms()
    npy_path = root / "test.npy"
    try:
        import numpy as np

        arr = np.load(str(npy_path))
        h = _sha256(npy_path.read_bytes())
        ok = (
            list(arr.shape) == expected["artifacts"]["test.npy"]["shape"]
            and h == expected["artifacts"]["test.npy"]["sha256"]
        )
        report["checks"]["test.npy"] = {"ok": ok, "sha256": h, "shape": list(arr.shape)}
        if not ok:
            report["ok"] = False
    except Exception as e:
        report["ok"] = False
        report["checks"]["test.npy"] = {"ok": False, "error": str(e)}
    report["timings_ms"]["npy_read"] = _ms() - t0

    # jpg
    t0 = _ms()
    jpg_path = root / "test.jpg"
    try:
        from PIL import Image

        img = Image.open(jpg_path)
        h = _sha256(jpg_path.read_bytes())
        ok = img.size == (8, 8) and h == expected["artifacts"]["test.jpg"]["sha256"]
        report["checks"]["test.jpg"] = {"ok": ok, "sha256": h, "size": list(img.size)}
        if not ok:
            report["ok"] = False
    except Exception as e:
        report["ok"] = False
        report["checks"]["test.jpg"] = {"ok": False, "error": str(e)}
    report["timings_ms"]["jpg_read"] = _ms() - t0

    out = root / "verify_meta.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def serve(root: Path, port: int) -> None:
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, obj: dict) -> None:
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            try:
                if self.path in ("/", "/healthz"):
                    self._json(200, {"ok": True, "service": "m2-r2-fuse-probe"})
                    return
                if self.path == "/probe/write":
                    self._json(200, run_write(root))
                    return
                if self.path == "/probe/verify":
                    self._json(200, run_verify(root))
                    return
                self._json(404, {"ok": False, "error": "not_found"})
            except Exception as e:
                self._json(
                    500,
                    {"ok": False, "error": str(e), "trace": traceback.format_exc()[-800:]},
                )

        def log_message(self, fmt: str, *args) -> None:  # noqa: A003
            sys.stderr.write("[probe-http] " + (fmt % args) + "\n")

    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["once", "verify", "serve", "write"], default="once")
    ap.add_argument("--root", required=True)
    ap.add_argument("--port", type=int, default=8099)
    args = ap.parse_args()
    root = Path(args.root)

    if args.mode in ("once", "write"):
        rep = run_write(root)
        print(json.dumps(rep))
        return 0 if rep.get("ok") else 1
    if args.mode == "verify":
        rep = run_verify(root)
        print(json.dumps(rep))
        return 0 if rep.get("ok") else 1
    serve(root, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
