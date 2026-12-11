#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnóstico rápido C: seek 29–36s, dump geometria YOLO+ear+raised."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.setdefault("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")

from app.config import reload_settings
from app.vision.detector import YuNetDetector
from app.vision.phone_yolo import (
    _context_reject_reason,
    _in_ear_zone_geometry,
    detect_phones,
    get_phone_detector_debug,
    reset_ear_stability_for_tests,
)
from app.vision.person_phone import _phone_in_ear_zone, _phone_raised_to_face

OUT = Path(__file__).resolve().parents[1] / "output"
VIDEO = Path(__file__).resolve().parents[1] / "input" / "FoneGrande.mp4"


def main() -> int:
    reload_settings()
    reset_ear_stability_for_tests()
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(VIDEO))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    start_f = int(29.0 * fps)
    end_f = int(36.0 * fps)
    cap.set(cv2.CAP_PROP_POS_FRAMES, start_f)
    rows = []
    idx = start_f
    while idx <= end_f:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % max(1, int(fps // 4)) != 0:  # ~4 Hz
            idx += 1
            continue
        dets = det.detect_detailed(frame)
        boxes = [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]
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
        face = boxes[0] if boxes else None
        phones = detect_phones(frame, person_boxes={"c1": pb}, wrists=None)
        dbg = get_phone_detector_debug()
        kept = []
        for ph in phones:
            phone_bb = (float(ph[0]), float(ph[1]), float(ph[2]), float(ph[3]))
            ar = (ph[2] * ph[3]) / max(pb[2] * pb[3], 1)
            kept.append(
                {
                    "bbox": list(map(float, ph[:4])),
                    "conf": float(ph[4]),
                    "hw": round(ph[3] / max(ph[2], 1), 3),
                    "area_ratio": round(ar, 4),
                    "width_frac": round(ph[2] / max(pb[2], 1), 3),
                    "h_over_ph": round(ph[3] / max(pb[3], 1), 3),
                    "in_ear_yolo": _in_ear_zone_geometry(ph, pb),
                    "in_ear_pp": _phone_in_ear_zone(phone_bb, face, pb) if face else None,
                    "raised": _phone_raised_to_face(phone_bb, face, pb) if face else None,
                    "rej0": _context_reject_reason(ph, pb, wrist_near=False, stable_hits=0),
                    "rej2": _context_reject_reason(ph, pb, wrist_near=False, stable_hits=2),
                    "rej_w": _context_reject_reason(ph, pb, wrist_near=True, stable_hits=0),
                }
            )
        # also inspect RAW detections before filter: from debug
        row = {
            "t": round(t, 3),
            "face": face,
            "person": [round(x, 1) for x in pb],
            "n_kept": len(phones),
            "kept": kept,
            "rejected": dbg.get("rejected_detections"),
            "detections_dbg": dbg.get("detections"),
        }
        rows.append(row)
        print(json.dumps({"t": row["t"], "n_kept": row["n_kept"], "kept": kept, "rej": row["rejected"]}, ensure_ascii=False))
        idx += 1
    cap.release()
    path = OUT / "C_FoneGrande_window_diag_fast.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print("WROTE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
