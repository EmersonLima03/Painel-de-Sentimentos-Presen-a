#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extrai contact sheets de frames para anotação VISUAL (sem pipeline)."""

from __future__ import annotations

import json
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "frames"


def extract(video_name: str, every_s: float = 2.0, max_side: int = 480) -> list[dict]:
    path = INPUT / video_name
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    step = max(1, int(round(fps * every_s)))
    dest = OUT / path.stem
    dest.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            t = idx / fps
            h, w = frame.shape[:2]
            scale = max_side / max(h, w)
            if scale < 1:
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
            out_path = dest / f"t{t:06.2f}s_f{idx:05d}.jpg"
            cv2.imwrite(str(out_path), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            rows.append({"t": round(t, 2), "frame": idx, "path": str(out_path)})
        idx += 1
    cap.release()
    meta = {"video": video_name, "fps": fps, "frames": n, "every_s": every_s, "contacts": rows}
    (dest / "contacts.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"{video_name}: {len(rows)} frames -> {dest}")
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    extract("E_mesa_uso.mp4", every_s=2.0)
    extract("P1-P5.mp4", every_s=1.5)
    # também I/F/EX/C para inspeção rápida se precisar
    for name, step in [
        ("Iperfil.mp4", 2.0),
        ("F_digitando.mp4", 3.0),
        ("EXseria.mp4", 2.0),
        ("EXnegativa.mp4", 2.0),
        ("FoneGrande.mp4", 2.5),
    ]:
        extract(name, every_s=step)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
