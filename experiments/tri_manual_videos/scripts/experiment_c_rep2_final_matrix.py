#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validação final in-memory: drop_hw thresholds + matriz curta."""

from __future__ import annotations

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
PROMO = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}


def install_drop(min_hw: float | None):
    import app.vision.phone_yolo as py

    if not hasattr(install_drop, "_orig"):
        install_drop._orig = py._filter_phones_with_person_context
    orig = install_drop._orig
    if min_hw is None:
        py._filter_phones_with_person_context = orig
        return

    def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
        kept = orig(phones, dets_debug, rejected, person_boxes, wrists=wrists)
        out, dbg = [], []
        for i, ph in enumerate(kept):
            hw = ph[3] / max(float(ph[2]), 1.0)
            if hw >= min_hw:
                rej = dict(dets_debug[i] if i < len(dets_debug) else {"bbox": list(ph[:4])})
                rej["reject_reason"] = f"aspect_tall_ge_{min_hw}"
                rejected.append(rej)
                continue
            out.append(ph)
            if i < len(dets_debug):
                dbg.append(dets_debug[i])
        dets_debug[:] = dbg
        return out

    py._filter_phones_with_person_context = filt


def run(video: Path, sample_hz: float = 2.0):
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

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
                    "t": t,
                    "phone_state": ph.get("state") if isinstance(ph, dict) else ph,
                }
            )
        idx += 1
    cap.release()
    return samples


def summarize(samples, phases=None):
    def pack(rows):
        return {
            "promo": sum(1 for r in rows if r["phone_state"] in PROMO),
            "near": sum(1 for r in rows if r["phone_state"] == "phone_near_person"),
            "states": Counter(r["phone_state"] for r in rows).most_common(5),
        }

    if not phases:
        return pack(samples)
    return {n: pack([r for r in samples if a <= r["t"] < b]) for n, a, b in phases}


def main():
    suite = [
        ("C2", "C_fone_rep2.mp4", None),
        ("C3", "C_fone_rep3.mp4", None),
        ("FG", "FoneGrande.mp4", None),
        ("P", "P1-P5.mp4", [("P1", 0, 11.5), ("P2", 11.5, 21), ("P3", 21, 23), ("P4", 23, 40)]),
        ("P5", "P5_idle_pickup.mp4", None),
        ("E", "E_mesa_uso.mp4", [("E1", 0, 36), ("E3", 43.5, 75)]),
    ]
    for thr in [None, 2.20, 2.15]:
        label = "baseline" if thr is None else f"drop>={thr}"
        print(f"\n===== {label} =====", flush=True)
        install_drop(thr)
        for name, vn, phases in suite:
            samples = run(INPUT / vn)
            s = summarize(samples, phases)
            print(f"  {name}: {s}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
