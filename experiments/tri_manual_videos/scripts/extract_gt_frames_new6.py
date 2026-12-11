#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Extrai frames densos para GT visual (SEM pipeline). Não altera app/."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "frames_gt_new6"


def extract(stem: str, every_s: float = 0.5) -> dict:
    path = INPUT / f"{stem}.mp4"
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = n / fps if fps > 0 else 0.0
    step = max(1, int(round(fps * every_s)))
    dest = OUT / stem
    dest.mkdir(parents=True, exist_ok=True)
    meta = []
    idx = 0
    saved = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % step == 0:
            t = idx / fps
            name = f"t{t:06.2f}s_f{idx:05d}.jpg"
            fp = dest / name
            # downscale for readable GT review
            h, w = frame.shape[:2]
            scale = min(1.0, 960.0 / max(w, 1))
            if scale < 1.0:
                frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
            cv2.imwrite(str(fp), frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
            meta.append({"t": round(t, 2), "frame": idx, "path": str(fp)})
            saved += 1
        idx += 1
    cap.release()
    info = {"video": path.name, "fps": fps, "frames": n, "duration_s": round(dur, 2), "every_s": every_s, "saved": saved, "samples": meta}
    (dest / "contacts.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    print(path.name, "dur=", dur, "saved=", saved)
    return info


def main() -> int:
    stems = [
        "C_fone_rep2",
        "C_fone_rep3",
        "L_mao_parcial_rosto",
        "L_uma_mao_cobrindo_rosto",
        "K_duas_maos_cobrindo_rosto",
        "HEADDOWN_rosto_invisivel_corpo_presente",
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    all_meta = {}
    for s in stems:
        all_meta[s] = extract(s, every_s=0.5)
    (OUT / "INDEX.json").write_text(json.dumps(all_meta, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
