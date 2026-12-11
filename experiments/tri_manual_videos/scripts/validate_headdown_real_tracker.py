#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
HEADDOWN end-to-end com tracker REAL (produção).
NÃO injeta track_id. NÃO altera app/config.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "headdown_real_tracker"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

VIDEO = INPUT / "HEADDOWN_rosto_invisivel_corpo_presente.mp4"
CAMERA_ID = "headdown-offline-real"


def _face_boxes(detector, frame):
    try:
        dets = detector.detect_detailed(frame)
    except Exception:
        dets = []
    return [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]


def extract_row(t: float, tracks: List[dict], person_tracks, tracker_debug: dict, n_faces: int) -> dict:
    # Prefer largest person track if multiple
    raw_pts = []
    for p in person_tracks or []:
        raw_pts.append(
            {
                "track_id": getattr(p, "track_id", None),
                "bbox": list(getattr(p, "bounding_box", ()) or []),
                "tracking_state": getattr(p, "tracking_state", None),
                "confidence": float(getattr(p, "tracking_confidence", 0) or 0),
                "seconds_since_det": getattr(p, "seconds_since_person_detection", None),
            }
        )

    tr = tracks[0] if tracks else {}
    if len(tracks) > 1:
        # pick track with largest person bbox area
        def area(tt):
            bb = tt.get("person_bbox") or tt.get("bbox") or [0, 0, 0, 0]
            return float(bb[2]) * float(bb[3]) if len(bb) >= 4 else 0.0

        tr = max(tracks, key=area)

    ident = tr.get("identity") or {}
    hs = tr.get("head_state") or {}
    dr = tr.get("drowsiness") or {}
    obs = tr.get("observability") or {}
    q = tr.get("observation_quality") or {}
    occ = tr.get("face_occlusion") or {}
    phone = tr.get("phone") or {}

    return {
        "t": round(t, 3),
        "n_person_tracks_raw": len(raw_pts),
        "raw_person_tracks": raw_pts,
        "tracker_backend": (tracker_debug or {}).get("tracker_backend"),
        "detections_count": (tracker_debug or {}).get("detections_count"),
        "person_tracks_count": (tracker_debug or {}).get("person_tracks_count"),
        "n_faces_yunet": n_faces,
        "person_track_id": tr.get("person_track_id") or tr.get("track_id"),
        "tracking_state": tr.get("tracking_state"),
        "person_bbox": tr.get("person_bbox") or tr.get("bbox"),
        "body_detected": obs.get("body_detected"),
        "face_bbox": tr.get("face_bbox"),
        "face_visible": ident.get("face_visible"),
        "eyes_observable": obs.get("eyes_observable"),
        "face_observable": obs.get("face_observable"),
        "quality_status": q.get("status") if isinstance(q, dict) else q,
        "identity_state": ident.get("identity_state") or ident.get("source"),
        "student_id": ident.get("student_id"),
        "face_confirmed": bool(ident.get("student_id")) and bool(ident.get("face_visible")),
        "identity_source": ident.get("source"),
        "head_state": hs.get("state") if isinstance(hs, dict) else hs,
        "head_reasons": list((hs or {}).get("reasons") or []) if isinstance(hs, dict) else [],
        "head_confidence": (hs or {}).get("confidence") if isinstance(hs, dict) else None,
        "drowsiness": dr.get("state") if isinstance(dr, dict) else dr,
        "drowsiness_reasons": list((dr or {}).get("reasons") or []) if isinstance(dr, dict) else [],
        "drowsiness_duration": (dr or {}).get("duration_seconds") if isinstance(dr, dict) else None,
        "face_occlusion": occ.get("state") if isinstance(occ, dict) else occ,
        "phone_state": phone.get("state") if isinstance(phone, dict) else phone,
        "n_analytics_tracks": len(tracks),
    }


def analyze(samples: List[dict]) -> Dict[str, Any]:
    tids = []
    for s in samples:
        tid = s.get("person_track_id")
        if tid:
            tids.append(tid)
        for rp in s.get("raw_person_tracks") or []:
            if rp.get("track_id"):
                tids.append(rp["track_id"])

    unique_tids = sorted(set(tids))
    head_seq = [(s["t"], s.get("head_state")) for s in samples]
    drow_seq = [(s["t"], s.get("drowsiness")) for s in samples]

    # continuous head_down_* segments
    def is_hd(st):
        return st is not None and "head_down" in str(st)

    segments = []
    cur = None
    for t, st in head_seq:
        if is_hd(st):
            if cur is None:
                cur = {"start": t, "end": t, "state": st, "states": Counter([st])}
            else:
                cur["end"] = t
                cur["states"][st] += 1
                if "persistent" in str(st):
                    cur["state"] = st
        else:
            if cur is not None:
                cur["duration"] = round(cur["end"] - cur["start"], 3)
                segments.append(cur)
                cur = None
    if cur is not None:
        cur["duration"] = round(cur["end"] - cur["start"], 3)
        segments.append(cur)

    first_hd = next((t for t, st in head_seq if is_hd(st)), None)
    first_persist = next((t for t, st in head_seq if st and "persistent" in str(st)), None)
    max_seg = max((seg["duration"] for seg in segments), default=0.0)

    # drowsiness FP during face-not-observable window (GT ~8-48)
    fp_sleep = []
    for s in samples:
        if 8.0 <= s["t"] <= 48.0:
            d = str(s.get("drowsiness") or "")
            if d in ("possible_drowsiness", "probable_drowsiness"):
                fp_sleep.append({"t": s["t"], "drowsiness": d, "reasons": s.get("drowsiness_reasons")})

    # track changes
    track_changes = []
    prev = None
    for s in samples:
        tid = s.get("person_track_id")
        if tid and prev is not None and tid != prev:
            track_changes.append({"t": s["t"], "from": prev, "to": tid})
        if tid:
            prev = tid

    # buckets for head_down continuous duration (use max segment overlapping GT down)
    bucket = {
        "<10s": False,
        "10-20s": False,
        "20-30s": False,
        "30-60s": False,
        ">60s": False,
    }
    behavior_by_bucket = {}
    for seg in segments:
        d = seg["duration"]
        if d < 10:
            key = "<10s"
        elif d < 20:
            key = "10-20s"
        elif d < 30:
            key = "20-30s"
        elif d < 60:
            key = "30-60s"
        else:
            key = ">60s"
        bucket[key] = True
        behavior_by_bucket[key] = {
            "segment": seg,
            "had_persistent": any("persistent" in str(k) for k in seg["states"]),
        }

    return {
        "unique_track_ids_seen": unique_tids,
        "n_unique_track_ids": len(unique_tids),
        "track_changes": track_changes,
        "head_down_segments": segments,
        "first_head_down_t": first_hd,
        "first_persistent_t": first_persist,
        "max_continuous_head_down_s": max_seg,
        "drowsiness_fp_in_gt_face_missing_window": fp_sleep,
        "drowsiness_counts": Counter(s.get("drowsiness") for s in samples).most_common(),
        "head_counts": Counter(s.get("head_state") for s in samples).most_common(),
        "identity_counts": Counter(s.get("identity_state") for s in samples).most_common(),
        "tracking_state_counts": Counter(s.get("tracking_state") for s in samples).most_common(),
        "body_detected_true": sum(1 for s in samples if s.get("body_detected") is True),
        "body_detected_false": sum(1 for s in samples if s.get("body_detected") is False),
        "n_faces_zero_in_down": sum(1 for s in samples if 8 <= s["t"] <= 48 and s.get("n_faces_yunet", 0) == 0),
        "n_faces_pos_in_down": sum(1 for s in samples if 8 <= s["t"] <= 48 and s.get("n_faces_yunet", 0) > 0),
        "duration_buckets_observed": bucket,
        "behavior_by_bucket": behavior_by_bucket,
        "tracker_backends": Counter(s.get("tracker_backend") for s in samples).most_common(),
    }


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.person_tracker import create_person_tracker

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    tracker = create_person_tracker(
        camera_id=CAMERA_ID,
        prefer_bytetrack=bool(getattr(settings, "person_tracking_prefer_bytetrack", True)),
        model_path=str(getattr(settings, "person_tracking_model_path", None) or "yolov8n.pt"),
        ttl_seconds=float(getattr(settings, "person_tracking_ttl_seconds", 8.0) or 8.0),
        max_time_lost_seconds=float(getattr(settings, "person_tracking_max_time_lost_seconds", 8.0) or 8.0),
        weak_max_time_lost_seconds=float(
            getattr(settings, "person_tracking_weak_max_time_lost_seconds", 2.0) or 2.0
        ),
        minimum_detection_confidence=float(
            getattr(settings, "person_tracking_min_detection_confidence", 0.40) or 0.40
        ),
        minimum_reassociation_iou=float(
            getattr(settings, "person_tracking_min_reassociation_iou", 0.30) or 0.30
        ),
        maximum_center_distance_ratio=float(
            getattr(settings, "person_tracking_max_center_distance_ratio", 0.35) or 0.35
        ),
        tracker_yaml=getattr(settings, "person_tracking_bytetrack_yaml", None),
    )

    cap = cv2.VideoCapture(str(VIDEO))
    if not cap.isOpened():
        print("FAIL open", VIDEO)
        return 1
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    sample_hz = 2.0
    every = max(1, int(round(fps / sample_hz)))
    print(
        f"[headdown-real] fps={fps:.2f} frames={n_frames} every={every} "
        f"backend_prefer=bytetrack tracker={type(tracker).__name__}",
        flush=True,
    )

    samples: List[dict] = []
    idx = 0
    t0 = time.time()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            # REAL tracker — no injected track_id
            person_tracks = tracker.update([], frame, t)
            tracker_debug = dict(getattr(tracker, "last_debug", {}) or {})
            faces = _face_boxes(detector, frame)
            matches = [{"confidence": 0.5} for _ in faces]  # sem aluno cadastrado → identity unknown
            tracks = eng.process_camera(
                camera_id=CAMERA_ID,
                frame=frame,
                matches=matches,
                boxes=faces,
                person_tracks=person_tracks or None,
                person_tracker_debug=tracker_debug,
                now=t,
            )
            row = extract_row(t, tracks, person_tracks, tracker_debug, len(faces))
            samples.append(row)
            if len(samples) % 10 == 0:
                print(
                    f"  t={t:.1f}s tid={row.get('person_track_id')} "
                    f"nraw={row.get('n_person_tracks_raw')} head={row.get('head_state')} "
                    f"drow={row.get('drowsiness')} faces={row.get('n_faces_yunet')} "
                    f"body={row.get('body_detected')} backend={row.get('tracker_backend')}",
                    flush=True,
                )
        idx += 1
    cap.release()

    summary = analyze(samples)
    meta = {
        "video": str(VIDEO.resolve()),
        "fps": fps,
        "frames": n_frames,
        "sample_hz": sample_hz,
        "sample_count": len(samples),
        "wall_s": round(time.time() - t0, 2),
        "camera_id": CAMERA_ID,
        "injected_track_id": False,
        "note": "create_person_tracker + YuNet + RealtimeAnalyticsEngine; sem student_id cadastrado",
    }
    out = {"meta": meta, "summary": summary, "samples": samples}
    path = OUT / "HEADDOWN_REAL_TRACKER.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("WROTE", path, flush=True)
    print("SUMMARY", json.dumps(summary, indent=2, ensure_ascii=False, default=str)[:4000], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
