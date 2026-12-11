#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mede face_area/person_area e quality por vídeo (amostra 2 Hz)."""

from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)


def main():
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.person_tracker import create_person_tracker

    videos = [
        "HEADDOWN_rosto_invisivel_corpo_presente.mp4",
        "F_digitando.mp4",
        "Iperfil.mp4",
        "L_uma_mao_cobrindo_rosto.mp4",
        "K_duas_maos_cobrindo_rosto.mp4",
    ]
    settings = reload_settings()
    for name in videos:
        video = INPUT / name
        eng = RealtimeAnalyticsEngine(settings)
        det = YuNetDetector(score_threshold=0.35)
        tracker = create_person_tracker(
            camera_id=f"ratio-{name[:8]}",
            prefer_bytetrack=True,
            model_path="yolov8n.pt",
            ttl_seconds=8.0,
            max_time_lost_seconds=8.0,
            weak_max_time_lost_seconds=2.0,
            minimum_detection_confidence=0.40,
            minimum_reassociation_iou=0.30,
            maximum_center_distance_ratio=0.35,
        )
        cap = cv2.VideoCapture(str(video))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25)
        every = max(1, int(round(fps / 2)))
        ratios = []
        qstat = Counter()
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if idx % every == 0:
                t = idx / fps
                pts = tracker.update([], frame, t)
                try:
                    faces = [
                        (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
                        for d in det.detect_detailed(frame)
                    ]
                except Exception:
                    faces = []
                tracks = eng.process_camera(
                    camera_id=f"ratio-{name[:8]}",
                    frame=frame,
                    matches=[{"confidence": 0.5} for _ in faces],
                    boxes=faces,
                    person_tracks=pts or None,
                    now=t,
                )
                if not tracks:
                    idx += 1
                    continue
                tr = tracks[0]
                if len(tracks) > 1:
                    tr = max(
                        tracks,
                        key=lambda tt: (tt.get("person_bbox") or [0, 0, 0, 0])[2]
                        * (tt.get("person_bbox") or [0, 0, 0, 0])[3],
                    )
                pb = tr.get("person_bbox")
                fb = tr.get("face_bbox")
                q = (tr.get("observation_quality") or {}).get("status")
                qstat[q] += 1
                if pb and fb and len(pb) >= 4 and len(fb) >= 4:
                    r = (float(fb[2]) * float(fb[3])) / max(1.0, float(pb[2]) * float(pb[3]))
                    ratios.append(r)
            idx += 1
        cap.release()
        ratios.sort()
        n = len(ratios)
        def pct(p):
            if not ratios:
                return None
            return round(ratios[min(n - 1, int(p * (n - 1)))], 3)
        print(
            name,
            "n_ratio",
            n,
            "p50",
            pct(0.5),
            "p90",
            pct(0.9),
            "p95",
            pct(0.95),
            "max",
            round(max(ratios), 3) if ratios else None,
            "ge055",
            sum(1 for r in ratios if r >= 0.55),
            "ge070",
            sum(1 for r in ratios if r >= 0.70),
            "ge085",
            sum(1 for r in ratios if r >= 0.85),
            "q",
            dict(qstat),
            flush=True,
        )


if __name__ == "__main__":
    main()
