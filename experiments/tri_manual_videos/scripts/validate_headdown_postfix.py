#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regressão pós-fix HEADDOWN continuity (código oficial)."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "headdown_pose_diag"
sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"


def run(video: Path, camera: str):
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.person_tracker import create_person_tracker

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    tracker = create_person_tracker(
        camera_id=camera,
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
    samples = []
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
                camera_id=camera,
                frame=frame,
                matches=[{"confidence": 0.5} for _ in faces],
                boxes=faces,
                person_tracks=pts or None,
                now=t,
            )
            tr = tracks[0] if tracks else {}
            if len(tracks) > 1:
                tr = max(
                    tracks,
                    key=lambda tt: float((tt.get("person_bbox") or [0, 0, 0, 0])[2])
                    * float((tt.get("person_bbox") or [0, 0, 0, 0])[3]),
                )
            hs = tr.get("head_state") or {}
            dr = tr.get("drowsiness") or {}
            occ = tr.get("face_occlusion") or {}
            samples.append(
                {
                    "t": round(t, 3),
                    "head": hs.get("state") if isinstance(hs, dict) else hs,
                    "drow": dr.get("state") if isinstance(dr, dict) else dr,
                    "occ": occ.get("state") if isinstance(occ, dict) else occ,
                }
            )
        idx += 1
    cap.release()
    return samples


def summarize_hd(samples):
    seq = [(s["t"], s.get("head")) for s in samples]
    win = [s for s in samples if 8 <= s["t"] <= 48]

    def is_hd(st):
        return st and "head_down" in str(st)

    segs, cur = [], None
    for t, st in seq:
        if is_hd(st):
            cur = {"start": t, "end": t} if cur is None else {**cur, "end": t}
        elif cur:
            cur["dur"] = round(cur["end"] - cur["start"], 3)
            segs.append(cur)
            cur = None
    if cur:
        cur["dur"] = round(cur["end"] - cur["start"], 3)
        segs.append(cur)
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(1 for s in samples if is_hd(s.get("head"))),
        "max_seg": max((x["dur"] for x in segs), default=0.0),
        "first_persist": next((t for t, st in seq if st == "head_down_persistent"), None),
        "drow_fp": sum(
            1
            for s in win
            if "possible" in str(s.get("drow") or "") or "probable" in str(s.get("drow") or "")
        ),
        "heads_win": Counter(s.get("head") for s in win).most_common(5),
        "occ_pos_win": sum(
            1
            for s in win
            if s.get("occ")
            in ("possible_face_occlusion_by_hand", "persistent_possible_face_occlusion")
        ),
        "segs": segs,
    }


def summarize_g(samples):
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(1 for s in samples if s.get("head") and "head_down" in str(s.get("head"))),
        "drow_fp": sum(
            1
            for s in samples
            if "possible" in str(s.get("drow") or "") or "probable" in str(s.get("drow") or "")
        ),
        "heads": Counter(s.get("head") for s in samples).most_common(5),
        "occ_pos": sum(
            1
            for s in samples
            if s.get("occ")
            in ("possible_face_occlusion_by_hand", "persistent_possible_face_occlusion")
        ),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    videos = {
        "HEADDOWN": INPUT / "HEADDOWN_rosto_invisivel_corpo_presente.mp4",
        "F": INPUT / "F_digitando.mp4",
        "I": INPUT / "Iperfil.mp4",
        "L": INPUT / "L_uma_mao_cobrindo_rosto.mp4",
        "K": INPUT / "K_duas_maos_cobrindo_rosto.mp4",
    }
    out = {}
    for name, path in videos.items():
        print(f"=== {name} ===", flush=True)
        samples = run(path, f"reg-{name}")
        m = summarize_hd(samples) if name == "HEADDOWN" else summarize_g(samples)
        out[name] = m
        print(json.dumps(m, ensure_ascii=False), flush=True)
    (OUT / "POSTFIX_REGRESSION.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
