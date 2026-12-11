#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Estabilidade do filtro sibling+tall em C_rep2 (5x) + smoke P1/E3."""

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


def clear_phone_globals():
    import app.vision.phone_yolo as py

    py._last_kept_phones = []
    py._last_kept_dets = []
    py._last_kept_ts = 0.0
    if hasattr(py, "_ear_stability"):
        py._ear_stability.clear()


def install_combo():
    import app.vision.phone_yolo as py

    if not hasattr(install_combo, "_orig"):
        install_combo._orig = py._filter_phones_with_person_context
    orig = install_combo._orig

    def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
        kept = orig(phones, dets_debug, rejected, person_boxes, wrists=wrists)
        ar_rej = [
            r
            for r in rejected
            if str(r.get("reject_reason") or "") == "aspect_ratio_unlikely_phone"
            and isinstance(r.get("bbox"), (list, tuple))
        ]
        out, dbg = [], []
        for i, ph in enumerate(kept):
            hw = ph[3] / max(float(ph[2]), 1.0)
            reason = None
            if hw >= 2.15:
                reason = "aspect_tall_borderline_phone"
            else:
                for r in ar_rej:
                    if py._iou_xywh(ph, tuple(r["bbox"])) >= 0.15:
                        reason = "sibling_aspect_ratio_unlikely_phone"
                        break
            if reason:
                rej = dict(dets_debug[i] if i < len(dets_debug) else {"bbox": list(ph[:4])})
                rej["reject_reason"] = reason
                rejected.append(rej)
                continue
            out.append(ph)
            if i < len(dets_debug):
                dbg.append(dets_debug[i])
        dets_debug[:] = dbg
        return out

    py._filter_phones_with_person_context = filt


def run(video: Path):
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

    clear_phone_globals()
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / 2.0)))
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
            samples.append(ph.get("state") if isinstance(ph, dict) else ph)
        idx += 1
    cap.release()
    promo = sum(1 for s in samples if s in PROMO)
    return promo, Counter(samples).most_common(5)


def main():
    install_combo()
    print("C2 stability (5x):", flush=True)
    for i in range(5):
        promo, states = run(INPUT / "C_fone_rep2.mp4")
        print(f"  run{i+1}: promo={promo} states={states}", flush=True)
    for vn in ["C_fone_rep3.mp4", "FoneGrande.mp4"]:
        promo, states = run(INPUT / vn)
        print(f"{vn}: promo={promo} states={states}", flush=True)

    # P1-P5 phases
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

    clear_phone_globals()
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(INPUT / "P1-P5.mp4"))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / 2.0)))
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
            samples.append((t, ph.get("state") if isinstance(ph, dict) else ph))
        idx += 1
    cap.release()
    phases = [("P1", 0, 11.5), ("P2", 11.5, 21), ("P3", 21, 23), ("P4", 23, 40)]
    for n, a, b in phases:
        rows = [s for t, s in samples if a <= t < b]
        print(f"{n}: promo={sum(1 for s in rows if s in PROMO)} states={Counter(rows).most_common(3)}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
