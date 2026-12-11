#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnóstico C: frames 30–35s de FoneGrande — geometria phone/ear/wrist (sem alterar app)."""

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
from app.vision.phone_yolo import (
    _context_reject_reason,
    _in_ear_zone_geometry,
    _wrist_near_phone,
    detect_phones,
    get_phone_detector_debug,
    reset_ear_stability_for_tests,
)
from app.vision.person_phone import _phone_in_ear_zone, _phone_raised_to_face
from app.vision.tracking_types import PersonTrack

OUT = Path(__file__).resolve().parents[1] / "output"
VIDEO = Path(__file__).resolve().parents[1] / "input" / "FoneGrande.mp4"


def main() -> int:
    reset_ear_stability_for_tests()
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    det = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(VIDEO))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    rows = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        # warm-up whole video lightly but dump dense in window
        dense = 30.0 <= t <= 35.5
        if dense or idx % max(1, int(round(fps))) == 0:
            try:
                dets = det.detect_detailed(frame)
            except Exception:
                dets = []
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
                    min(float(fw) - (x - 0.6 * w), w * 2.4),
                    min(float(fh) - (y - 0.4 * h), h * 3.8),
                )
            else:
                pb = (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)
            person = PersonTrack(
                track_id="c1",
                camera_id="c",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="c",
                frame=frame,
                matches=[{"confidence": 0.5} for _ in boxes] or [{"confidence": 0.0}],
                boxes=boxes,
                person_tracks=[person],
                now=t,
            )
            if dense:
                # raw YOLO path with context
                wrists = None
                # try extract wrists from engine cache pose
                for attr in dir(eng):
                    if "cache" in attr.lower():
                        obj = getattr(eng, attr, None)
                        if isinstance(obj, dict) and obj:
                            c = next(iter(obj.values()))
                            pose = getattr(c, "body_pose", None) or getattr(c, "pose", None) or {}
                            break
                dbg_before = get_phone_detector_debug()
                phones = detect_phones(frame, person_boxes={"c1": pb}, wrists=wrists)
                dbg = get_phone_detector_debug()
                face = boxes[0] if boxes else None
                per_phone = []
                for ph in phones:
                    phone_bb = (float(ph[0]), float(ph[1]), float(ph[2]), float(ph[3]))
                    conf = float(ph[4])
                    hw = ph[3] / max(ph[2], 1)
                    area_ratio = (ph[2] * ph[3]) / max(pb[2] * pb[3], 1)
                    in_ear_yolo = _in_ear_zone_geometry(ph, pb)
                    in_ear_pp = _phone_in_ear_zone(phone_bb, face, pb) if face else None
                    raised = _phone_raised_to_face(phone_bb, face, pb) if face else None
                    rej = _context_reject_reason(ph, pb, wrist_near=False, stable_hits=0)
                    rej2 = _context_reject_reason(ph, pb, wrist_near=False, stable_hits=3)
                    rej_w = _context_reject_reason(ph, pb, wrist_near=True, stable_hits=0)
                    per_phone.append(
                        {
                            "bbox": list(ph[:4]),
                            "conf": conf,
                            "hw": round(hw, 3),
                            "area_ratio": round(area_ratio, 4),
                            "width_frac": round(ph[2] / max(pb[2], 1), 3),
                            "in_ear_yolo": in_ear_yolo,
                            "in_ear_person_phone": in_ear_pp,
                            "raised_to_face": raised,
                            "reject_stable0": rej,
                            "reject_stable3": rej2,
                            "reject_wrist": rej_w,
                        }
                    )
                tr = tracks[0] if tracks else {}
                phone = tr.get("phone") or {}
                rows.append(
                    {
                        "t": round(t, 3),
                        "n_faces": len(boxes),
                        "face": boxes[0] if boxes else None,
                        "person": pb,
                        "phone_state": phone.get("state"),
                        "phone_reasons": phone.get("reasons"),
                        "rejected": (dbg or {}).get("rejected_detections"),
                        "detections": (dbg or {}).get("detections"),
                        "phones_kept": per_phone,
                        "n_phones_kept": len(phones),
                    }
                )
                print(
                    f"t={t:.2f} state={phone.get('state')} n_ph={len(phones)} "
                    f"rej={[(r.get('reject_reason') if isinstance(r, dict) else r) for r in ((dbg or {}).get('rejected_detections') or [])][:3]} "
                    f"kept={per_phone}"
                )
        idx += 1
    cap.release()
    outp = OUT / "C_FoneGrande_window_diag.json"
    outp.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    print("wrote", outp, "n=", len(rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
