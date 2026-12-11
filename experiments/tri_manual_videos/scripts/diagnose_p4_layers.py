#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Diagnóstico read-only P4 (23–40s): YOLO bruto vs filtros vs associação vs estado.
NÃO altera app/, configs, thresholds do produto.
"""

from __future__ import annotations

import csv
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRESENCA_ROOT = ROOT.parents[1]
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"
OUT_DIR = OUTPUT_DIR / "p4_diag"


def _ensure_path() -> None:
    p = str(PRESENCA_ROOT)
    if p not in sys.path:
        sys.path.insert(0, p)
    os.chdir(PRESENCA_ROOT)
    os.environ.setdefault("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")


def _face_boxes(detector, frame):
    try:
        dets = detector.detect_detailed(frame)
    except Exception:
        dets = []
    out = []
    for d in dets:
        x, y, w, h = d.bbox
        out.append((float(x), float(y), float(w), float(h)))
    return out


def _person_from_face(faces, frame_shape):
    fh, fw = frame_shape[:2]
    if faces:
        x, y, w, h = faces[0]
        px = max(0.0, x - 0.6 * w)
        py = max(0.0, y - 0.4 * h)
        pw = min(float(fw) - px, w * 2.4)
        ph = min(float(fh) - py, h * 3.8)
        return (px, py, max(pw, 40.0), max(ph, 80.0))
    return (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)


def _area(bb):
    if not bb or len(bb) < 4:
        return 0.0
    return float(bb[2]) * float(bb[3])


def _summarize_dets(dets: List[dict]) -> Dict[str, Any]:
    if not dets:
        return {
            "n": 0,
            "conf_mean": None,
            "conf_min": None,
            "conf_max": None,
            "area_mean": None,
            "sources": [],
            "held": False,
            "bboxes": [],
        }
    confs = [float(d.get("confidence") or 0) for d in dets]
    areas = [_area(d.get("bbox")) for d in dets]
    return {
        "n": len(dets),
        "conf_mean": round(sum(confs) / len(confs), 4),
        "conf_min": round(min(confs), 4),
        "conf_max": round(max(confs), 4),
        "area_mean": round(sum(areas) / len(areas), 1),
        "sources": sorted({str(d.get("source") or "?") for d in dets}),
        "held": any(bool(d.get("held")) for d in dets),
        "bboxes": [d.get("bbox") for d in dets[:3]],
    }


def _probe_yolo_raw(model, frame, conf: float = 0.05) -> List[dict]:
    """Probe paralelo (não altera settings do app): class 67 cell phone."""
    results = model.predict(frame, verbose=False, conf=conf, classes=[67])
    out = []
    for r in results:
        if r.boxes is None:
            continue
        for box in r.boxes:
            xyxy = box.xyxy[0].tolist()
            x1, y1, x2, y2 = [int(v) for v in xyxy]
            c = float(box.conf[0]) if box.conf is not None else 0.0
            w, h = x2 - x1, y2 - y1
            out.append(
                {
                    "confidence": round(c, 4),
                    "bbox": [x1, y1, w, h],
                    "area": w * h,
                    "hw": round(h / max(w, 1), 3),
                    "wh": round(w / max(h, 1), 3),
                    "above_product_thr_0_42": c >= 0.42,
                    "above_torso_thr_0_30": c >= 0.30,
                }
            )
    return out


def run() -> Dict[str, Any]:
    _ensure_path()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    from app.config import reload_settings, get_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import (
        get_phone_detector_debug,
        reset_ear_stability_for_tests,
        detect_phones,
    )
    from app.vision.tracking_types import PersonTrack
    from ultralytics import YOLO

    settings = reload_settings()
    reset_ear_stability_for_tests()

    video = INPUT_DIR / "P1-P5.mp4"
    if not video.is_file():
        raise FileNotFoundError(video)

    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    model_path = getattr(settings, "phone_yolo_model_path", None) or "data/models/yolov8n.pt"
    probe_model = YOLO(model_path)

    conf_thr = float(getattr(settings, "phone_yolo_conf_threshold", 0.42))
    torso_thr = float(getattr(settings, "phone_yolo_torso_conf_threshold", 0.30))

    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    sample_hz = 2.0
    sample_every = max(1, int(round(fps / sample_hz)))

    t_start, t_end = 20.0, 42.0
    rows: List[Dict[str, Any]] = []
    idx = 0
    print(
        f"[p4_diag] fps={fps:.2f} every={sample_every} "
        f"conf={conf_thr} torso={torso_thr} model={model_path}"
    )

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if t > t_end + 0.05:
            break
        if t >= t_start and idx % sample_every == 0:
            faces = _face_boxes(detector, frame)
            pb = _person_from_face(faces, frame.shape)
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
            track = tracks[0] if tracks else {}
            phone = (track.get("phone") or {}) if isinstance(track, dict) else {}
            dbg = get_phone_detector_debug() or {}
            dets = list(dbg.get("detections") or [])
            rejs = list(dbg.get("rejected_detections") or [])
            det_sum = _summarize_dets(dets)
            rej_reasons = Counter(
                str(r.get("reject_reason") or r.get("reason") or "?") for r in rejs
            )
            probe = _probe_yolo_raw(probe_model, frame, conf=0.05)
            probe_sum = _summarize_dets(
                [{"confidence": p["confidence"], "bbox": p["bbox"], "source": "probe"} for p in probe]
            )
            probe_above_42 = sum(1 for p in probe if p["above_product_thr_0_42"])
            probe_above_30 = sum(1 for p in probe if p["above_torso_thr_0_30"])
            probe_max = max((p["confidence"] for p in probe), default=None)

            layer = "unknown"
            n_pipe = int(dbg.get("detections_count") or len(dets) or 0)
            held = bool(dbg.get("detection_hold_active"))
            if n_pipe > 0 or held:
                # Detecção chegou ao associador
                state = phone.get("state") if isinstance(phone, dict) else None
                if state in (None, "not_detected", ""):
                    layer = "ASSOCIATION_OR_STATE"
                else:
                    layer = "OK_THROUGH_STATE"
            elif rejs:
                layer = "FILTER_POST_YOLO"
            elif probe and probe_max is not None and probe_max < conf_thr and probe_above_30 == 0:
                layer = "YOLO_BELOW_THRESHOLD"
            elif probe and probe_above_42 == 0 and probe_above_30 > 0:
                layer = "YOLO_BELOW_FULL_ABOVE_TORSO_ONLY"
            elif probe and probe_above_42 > 0:
                # Probe sees >=0.42 but pipeline empty → filter/ROI path inconsistency
                layer = "PIPELINE_FILTER_OR_ROI_MISS"
            elif not probe:
                layer = "YOLO_NO_DETECTION"
            else:
                layer = "YOLO_WEAK_OR_MISS"

            row = {
                "t": round(t, 3),
                "frame_idx": idx,
                "phone_state": phone.get("state") if isinstance(phone, dict) else None,
                "phone_reasons": list((phone or {}).get("reasons") or [])
                if isinstance(phone, dict)
                else [],
                "phone_duration": (phone or {}).get("duration_seconds")
                if isinstance(phone, dict)
                else None,
                "yolo_status": dbg.get("status"),
                "conf_threshold": dbg.get("conf_threshold"),
                "torso_conf_threshold": dbg.get("torso_conf_threshold"),
                "detections_count": n_pipe,
                "detection_hold_active": held,
                "det_conf_mean": det_sum["conf_mean"],
                "det_conf_min": det_sum["conf_min"],
                "det_conf_max": det_sum["conf_max"],
                "det_area_mean": det_sum["area_mean"],
                "det_sources": "|".join(det_sum["sources"]),
                "det_bboxes": json.dumps(det_sum["bboxes"]),
                "rejected_count": len(rejs),
                "rejected_reasons": "|".join(f"{k}:{v}" for k, v in sorted(rej_reasons.items())),
                "rejected_conf_max": max(
                    (float(r.get("confidence") or 0) for r in rejs), default=None
                ),
                "probe_n": len(probe),
                "probe_conf_max": probe_max,
                "probe_conf_mean": probe_sum["conf_mean"],
                "probe_area_mean": probe_sum["area_mean"],
                "probe_n_above_0_42": probe_above_42,
                "probe_n_above_0_30": probe_above_30,
                "probe_bboxes": json.dumps([p["bbox"] for p in probe[:3]]),
                "person_bbox": json.dumps([round(v, 1) for v in pb]),
                "failure_layer_hint": layer,
            }
            rows.append(row)
            if len(rows) % 4 == 0:
                print(
                    f"  t={t:.1f} state={row['phone_state']} pipe_n={n_pipe} "
                    f"hold={held} probe_n={len(probe)} probe_max={probe_max} layer={layer}"
                )
        idx += 1
    cap.release()

    # Interval stats
    intervals = [
        ("22-27", 22.0, 27.0),
        ("27-32", 27.0, 32.0),
        ("32-36", 32.0, 36.0),
        ("36-40", 36.0, 40.0),
        ("23-26.5", 23.0, 26.5),
        ("26.5-40", 26.5, 40.0),
        ("P4_23-40", 23.0, 40.0),
    ]

    def interval_stats(a: float, b: float) -> Dict[str, Any]:
        sub = [r for r in rows if a <= float(r["t"]) < b]
        n = len(sub)
        if n == 0:
            return {"frames": 0}
        with_yolo = [r for r in sub if int(r["detections_count"] or 0) > 0 or r["detection_hold_active"]]
        without = n - len(with_yolo)
        confs = [float(r["det_conf_mean"]) for r in with_yolo if r["det_conf_mean"] is not None]
        areas = [float(r["det_area_mean"]) for r in with_yolo if r["det_area_mean"] is not None]
        with_track_hold = sum(1 for r in sub if r["detection_hold_active"])
        with_assoc = sum(
            1
            for r in sub
            if r["phone_state"]
            not in (None, "not_detected", "")
        )
        probe_any = sum(1 for r in sub if int(r["probe_n"] or 0) > 0)
        probe_above42 = sum(1 for r in sub if int(r["probe_n_above_0_42"] or 0) > 0)
        probe_confs = [float(r["probe_conf_max"]) for r in sub if r["probe_conf_max"] is not None]
        states = Counter(str(r["phone_state"] or "") for r in sub)
        layers = Counter(str(r["failure_layer_hint"] or "") for r in sub)
        rej = Counter()
        for r in sub:
            s = r.get("rejected_reasons") or ""
            if s:
                for part in s.split("|"):
                    if ":" in part:
                        k, v = part.rsplit(":", 1)
                        try:
                            rej[k] += int(v)
                        except ValueError:
                            rej[k] += 1
        return {
            "frames": n,
            "frames_with_pipeline_yolo": len(with_yolo),
            "frames_without_pipeline_yolo": without,
            "pct_with_pipeline_yolo": round(100.0 * len(with_yolo) / n, 1),
            "pct_detection_hold": round(100.0 * with_track_hold / n, 1),
            "pct_with_association_state": round(100.0 * with_assoc / n, 1),
            "det_conf_mean": round(sum(confs) / len(confs), 4) if confs else None,
            "det_conf_min": round(min(confs), 4) if confs else None,
            "det_conf_max": round(max(confs), 4) if confs else None,
            "det_area_mean": round(sum(areas) / len(areas), 1) if areas else None,
            "probe_pct_any_detection": round(100.0 * probe_any / n, 1),
            "probe_pct_above_0_42": round(100.0 * probe_above42 / n, 1),
            "probe_conf_mean_of_max": round(sum(probe_confs) / len(probe_confs), 4)
            if probe_confs
            else None,
            "probe_conf_min_of_max": round(min(probe_confs), 4) if probe_confs else None,
            "probe_conf_max_of_max": round(max(probe_confs), 4) if probe_confs else None,
            "phone_state_counts": dict(states),
            "layer_hint_counts": dict(layers),
            "rejected_reason_totals": dict(rej),
        }

    # First failure frame: transition from associated → not_detected with empty pipe
    first_fail = None
    for i, r in enumerate(rows):
        if float(r["t"]) < 23.0:
            continue
        if r["phone_state"] == "not_detected" and int(r["detections_count"] or 0) == 0:
            prev = rows[i - 1] if i > 0 else None
            if prev and prev["phone_state"] not in (None, "not_detected", ""):
                first_fail = {
                    "t": r["t"],
                    "frame_idx": r["frame_idx"],
                    "prev_t": prev["t"],
                    "prev_state": prev["phone_state"],
                    "prev_detections_count": prev["detections_count"],
                    "prev_hold": prev["detection_hold_active"],
                    "probe_conf_max": r["probe_conf_max"],
                    "probe_n": r["probe_n"],
                    "layer": r["failure_layer_hint"],
                }
                break

    summary = {
        "video": str(video.resolve()),
        "settings": {
            "phone_yolo_conf_threshold": conf_thr,
            "phone_yolo_torso_conf_threshold": torso_thr,
            "model_path": model_path,
            "detection_hold_seconds": 3.0,
            "note": "thresholds lidos; NÃO alterados",
        },
        "sample_hz": sample_hz,
        "first_failure": first_fail,
        "intervals": {label: interval_stats(a, b) for label, a, b in intervals},
        "row_count": len(rows),
    }

    json_path = OUT_DIR / "p4_frame_diag.json"
    csv_path = OUT_DIR / "p4_frame_diag.csv"
    summary_path = OUT_DIR / "p4_interval_summary.json"

    json_path.write_text(
        json.dumps({"summary": summary, "frames": rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    fields = list(rows[0].keys()) if rows else []
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            rr = dict(r)
            rr["phone_reasons"] = "|".join(rr.get("phone_reasons") or [])
            w.writerow(rr)

    print(f"[p4_diag] wrote {csv_path}")
    print(f"[p4_diag] first_fail={first_fail}")
    print(json.dumps(summary["intervals"], indent=2, ensure_ascii=False)[:4000])
    return summary


if __name__ == "__main__":
    run()
