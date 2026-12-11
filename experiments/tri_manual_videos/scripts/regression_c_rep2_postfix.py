#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regressão oficial pós-fix C_fone_rep2 (código já alterado)."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import cv2

os.chdir(r"c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\Presenca")
sys.path.insert(0, ".")
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

INPUT = Path("experiments/tri_manual_videos/input")
OUT = Path("experiments/tri_manual_videos/output/c_rep2_diag")
PROMO = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}


def clear_globals():
    from app.vision.phone_yolo import reset_ear_stability_for_tests

    reset_ear_stability_for_tests()


def run(video: Path, sample_hz: float = 2.0):
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

    clear_globals()
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / sample_hz)))
    samples = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            try:
                faces = [
                    (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
                    for d in det.detect_detailed(frame)
                ]
            except Exception:
                faces = []
            fh, fw = frame.shape[:2]
            if faces:
                x, y, w, h = faces[0]
                pb = (
                    max(0.0, x - 0.6 * w),
                    max(0.0, y - 0.4 * h),
                    min(float(fw) - max(0.0, x - 0.6 * w), w * 2.4),
                    min(float(fh) - max(0.0, y - 0.4 * h), h * 3.8),
                )
            else:
                pb = (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)
            person = PersonTrack(
                track_id="tri-manual-person-1",
                camera_id="tri-manual-offline",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="tri-manual-offline",
                frame=frame,
                matches=[{"confidence": 0.5} for _ in faces] or [{"confidence": 0.0}],
                boxes=faces,
                person_tracks=[person],
                now=t,
            )
            ph = (tracks[0].get("phone") if tracks else {}) or {}
            samples.append(
                {
                    "t": round(t, 3),
                    "phone_state": ph.get("state") if isinstance(ph, dict) else ph,
                    "phone_reasons": list((ph or {}).get("reasons") or [])
                    if isinstance(ph, dict)
                    else [],
                }
            )
        idx += 1
    cap.release()
    return samples


def pack(samples, t0=None, t1=None):
    rows = samples if t0 is None else [r for r in samples if t0 <= r["t"] < t1]
    return {
        "n": len(rows),
        "promo": sum(1 for r in rows if r["phone_state"] in PROMO),
        "near": sum(1 for r in rows if r["phone_state"] == "phone_near_person"),
        "states": Counter(r["phone_state"] for r in rows).most_common(6),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    suite = [
        ("C_fone_rep2", None),
        ("C_fone_rep3", None),
        ("FoneGrande", None),
        ("F_digitando", None),
        ("Iperfil", None),
        ("P1-P5", [("P1", 0, 11.5), ("P2", 11.5, 21), ("P3", 21, 23), ("P4", 23, 40)]),
        ("P5_idle_pickup", None),
        ("E_mesa_uso", [("E1", 0, 36), ("E2", 36, 43.5), ("E3", 43.5, 75), ("E4", 75, 100.4)]),
    ]
    # EX if present
    for stem in ["EXseria", "EXnegativa"]:
        if (INPUT / f"{stem}.mp4").is_file():
            suite.append((stem, None))

    results = {}
    for stem, phases in suite:
        vp = INPUT / f"{stem}.mp4"
        if not vp.is_file():
            results[stem] = {"missing": True}
            print(f"MISSING {stem}", flush=True)
            continue
        print(f"RUN {stem}...", flush=True)
        samples = run(vp)
        if phases is None:
            results[stem] = pack(samples)
            print(f"  {results[stem]}", flush=True)
        else:
            results[stem] = {n: pack(samples, a, b) for n, a, b in phases}
            print(f"  {results[stem]}", flush=True)

    path = OUT / "POSTFIX_REGRESSION.json"
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("WROTE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
