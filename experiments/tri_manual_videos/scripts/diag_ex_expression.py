#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnóstico EX: FER bruto + frown/smile boost por frame (EXseria / EXnegativa)."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.setdefault("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")

from app.config import reload_settings
from app.pipeline.analytics_track import RealtimeAnalyticsEngine
from app.vision.detector import YuNetDetector
from app.vision.tracking_types import PersonTrack

OUT = Path(__file__).resolve().parents[1] / "output"
INPUT = Path(__file__).resolve().parents[1] / "input"


def run_one(name: str) -> list:
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(INPUT / name))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    every = max(1, int(round(fps / 2)))
    rows = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            dets = det.detect_detailed(frame)
            boxes = [
                (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
                for d in dets
            ]
            fh, fw = frame.shape[:2]
            if boxes:
                x, y, w, h = boxes[0]
                pb = (
                    max(0.0, x - 0.6 * w),
                    max(0.0, y - 0.4 * h),
                    min(float(fw) - max(0.0, x - 0.6 * w), w * 2.4),
                    min(float(fh) - max(0.0, y - 0.4 * h), h * 3.8),
                )
            else:
                pb = (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)
            person = PersonTrack(
                track_id="ex",
                camera_id="ex",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="ex",
                frame=frame,
                matches=[{"confidence": 0.5} for _ in boxes] or [{"confidence": 0.0}],
                boxes=boxes,
                person_tracks=[person],
                now=t,
            )
            ff = {}
            for attr in dir(eng):
                if "cache" in attr.lower():
                    obj = getattr(eng, attr, None)
                    if isinstance(obj, dict) and obj:
                        c = next(iter(obj.values()))
                        ff = getattr(c, "facial_features", None) or {}
                        break
            tr = tracks[0] if tracks else {}
            expr = tr.get("expression") or {}
            rows.append(
                {
                    "t": round(t, 2),
                    "smoothed": expr.get("smoothed_state"),
                    "normalized": expr.get("normalized_state"),
                    "raw": expr.get("raw_label") or expr.get("provider_label"),
                    "conf": expr.get("confidence"),
                    "status": expr.get("status"),
                    "frown_boost": expr.get("frown_boost"),
                    "smile_boost": expr.get("smile_boost"),
                    "frown_score": ff.get("frown_score"),
                    "smile_score": ff.get("smile_score"),
                    "mouth_open": ff.get("mouth_open_score"),
                    "ear": ff.get("average_eye_openness"),
                }
            )
            if len(rows) % 10 == 0:
                print(name, rows[-1])
        idx += 1
    cap.release()
    return rows


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("EXseria.mp4", "EXnegativa.mp4"):
        rows = run_one(name)
        path = OUT / f"{Path(name).stem}_expr_diag.json"
        path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
        from collections import Counter

        print(
            "SUMMARY",
            name,
            Counter(r["smoothed"] for r in rows if r["t"] >= 2),
            "frown",
            Counter(r["frown_boost"] for r in rows if r["t"] >= 2),
            "frown_score med",
            sorted([r["frown_score"] for r in rows if r.get("frown_score") is not None])[
                len([r for r in rows if r.get("frown_score") is not None]) // 2
            ]
            if any(r.get("frown_score") is not None for r in rows)
            else None,
        )
        print("WROTE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
