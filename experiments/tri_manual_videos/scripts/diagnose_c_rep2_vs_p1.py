#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Diagnóstico C_fone_rep2 vs P1 (e fases P) — SEM alterar código oficial.
Extrai métricas de detecção/associação e testa candidatos em memória.
"""

from __future__ import annotations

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
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "c_rep2_diag"
OUT.mkdir(parents=True, exist_ok=True)

BBox = Tuple[float, float, float, float]


def setup():
    sys.path.insert(0, str(PRESENCA))
    os.chdir(PRESENCA)
    os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"


def center(b):
    return b[0] + b[2] / 2.0, b[1] + b[3] / 2.0


def metrics_for_det(ph, face, person, wrists, frame_wh, rejected_same_frame):
    from app.vision.person_phone import (
        _dist_norm,
        _near_wrist,
        _phone_lateral_to_face,
        _phone_in_ear_zone,
        _phone_raised_to_face,
        _bbox_intersection_area,
    )

    fw, fh = frame_wh
    x, y, w, h, conf = ph
    phone = (float(x), float(y), float(w), float(h))
    hw = h / max(w, 1)
    wh = w / max(h, 1)
    area = max(1.0, w * h)
    frame_area = max(1.0, fw * fh)
    person_area = max(1.0, person[2] * person[3])
    face_area = max(1.0, face[2] * face[3]) if face else None
    pcx, pcy = center(phone)
    fcx, fcy = center(face) if face else (None, None)
    rcx, rcy = center(person)
    wrist_dists = []
    wrist_near = False
    for wp in wrists or []:
        d = ((pcx - wp[0]) ** 2 + (pcy - wp[1]) ** 2) ** 0.5 / max(
            1.0, (person[2] ** 2 + person[3] ** 2) ** 0.5
        )
        wrist_dists.append(round(d, 4))
        if _near_wrist(phone, wp, person):
            wrist_near = True
    # overlap with a synthetic wrist bbox (20px radius) if any
    wrist_overlap = 0.0
    if wrists:
        wr = wrists[0]
        wb = (wr[0] - 20, wr[1] - 20, 40, 40)
        wrist_overlap = _bbox_intersection_area(phone, wb) / area

    return {
        "conf": round(float(conf), 4),
        "bbox": [int(x), int(y), int(w), int(h)],
        "aspect_hw": round(hw, 3),
        "aspect_wh": round(wh, 3),
        "area_rel_frame": round(area / frame_area, 5),
        "area_rel_person": round(area / person_area, 5),
        "area_rel_face": round(area / face_area, 5) if face_area else None,
        "dx_face_norm": round(abs(pcx - fcx) / max(face[2], 1), 3) if face else None,
        "dy_face_norm": round(abs(pcy - fcy) / max(face[3], 3), 3) if face else None,
        "rel_x_person": round((pcx - person[0]) / max(person[2], 1), 3),
        "rel_y_person": round((pcy - person[1]) / max(person[3], 1), 3),
        "near_dist_norm_person": round(_dist_norm(phone, person), 4),
        "wrist_near": wrist_near,
        "wrist_dist_min": min(wrist_dists) if wrist_dists else None,
        "wrist_overlap_frac": round(wrist_overlap, 4),
        "lateral_to_face": bool(face and _phone_lateral_to_face(phone, face)),
        "in_ear_zone_assoc": bool(_phone_in_ear_zone(phone, face, person)),
        "raised_to_face": bool(_phone_raised_to_face(phone, face, person)),
        "rejected_ar_same_frame": [
            {
                "conf": r.get("confidence"),
                "bbox": r.get("bbox"),
                "hw": r.get("height_width_ratio"),
                "source": r.get("source"),
            }
            for r in (rejected_same_frame or [])
            if r.get("reject_reason") == "aspect_ratio_unlikely_phone"
        ],
    }


def grab_wrists_from_track(tr) -> List[Tuple[float, float]]:
    # pose wrist points if present in track debug
    pose = tr.get("pose") or {}
    pts = pose.get("wrists") or pose.get("wrist_points") or []
    out = []
    for p in pts:
        if isinstance(p, (list, tuple)) and len(p) >= 2:
            out.append((float(p[0]), float(p[1])))
    # facial/body landmarks sometimes expose wrists elsewhere
    ff = tr.get("facial_features") or {}
    for k in ("left_wrist", "right_wrist"):
        v = ff.get(k)
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            out.append((float(v[0]), float(v[1])))
    return out


def sample_video(stem: str, phases: List[Tuple[str, float, float]], sample_hz=2.0):
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import detect_phones, get_phone_detector_debug
    from app.vision.tracking_types import PersonTrack
    from app.vision import body_pose

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    path = INPUT / f"{stem}.mp4"
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    every = max(1, int(round(fps / sample_hz)))
    rows = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            phase = None
            for name, a, b in phases:
                if a <= t < b:
                    phase = name
                    break
            if phase is None and phases:
                idx += 1
                continue
            faces = []
            try:
                faces = [
                    (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
                    for d in detector.detect_detailed(frame)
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
                track_id="diag-1",
                camera_id="diag",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            # wrists via body pose if available
            wrists_map = {}
            try:
                pose = body_pose.estimate_body_pose(frame, pb) if hasattr(body_pose, "estimate_body_pose") else None
            except Exception:
                pose = None
            # fallback: use engine process to populate association
            tracks = eng.process_camera(
                camera_id="diag",
                frame=frame,
                matches=[{"confidence": 0.5}],
                boxes=faces,
                person_tracks=[person],
                now=t,
            )
            tr = tracks[0] if tracks else {}
            phone = tr.get("phone") or {}
            dbg = get_phone_detector_debug() or {}
            dets = dbg.get("detections") or []
            rej = dbg.get("rejected_detections") or []
            # get wrists from engine observability / pose cache if any
            wrists = []
            # PersonPhoneAssociator uses MediaPipe wrists internally; recover from phone reasons + re-detect
            # Re-run detect with person to get same phones
            phones = detect_phones(frame, person_boxes={"diag-1": pb}, wrists=None)
            # try body pose wrists from analytics cache
            bp = tr.get("body_pose") or tr.get("pose") or {}
            for key in ("left_wrist_xy", "right_wrist_xy", "wrists"):
                v = bp.get(key)
                if isinstance(v, list) and v and isinstance(v[0], (int, float)):
                    wrists.append((float(v[0]), float(v[1])))
                elif isinstance(v, list):
                    for p in v:
                        if isinstance(p, (list, tuple)) and len(p) >= 2:
                            wrists.append((float(p[0]), float(p[1])))

            face = faces[0] if faces else None
            det_metrics = []
            for d in dets:
                bb = d.get("bbox") or [0, 0, 0, 0]
                conf = float(d.get("confidence") or 0)
                ph = (bb[0], bb[1], bb[2], bb[3], conf)
                det_metrics.append(
                    {
                        **metrics_for_det(ph, face, pb, wrists, (fw, fh), rej),
                        "source": d.get("source"),
                        "held": d.get("held"),
                    }
                )
            # if association says near_wrist but no dets in debug, still record phone state
            rows.append(
                {
                    "video": stem,
                    "phase": phase,
                    "t": round(t, 3),
                    "phone_state": phone.get("state"),
                    "phone_reasons": list(phone.get("reasons") or []),
                    "phone_conf": phone.get("confidence"),
                    "n_faces": len(faces),
                    "n_dets": len(dets),
                    "n_rejected_ar": sum(
                        1 for r in rej if r.get("reject_reason") == "aspect_ratio_unlikely_phone"
                    ),
                    "detections": det_metrics,
                    "rejected_ar": [
                        {
                            "conf": r.get("confidence"),
                            "bbox": r.get("bbox"),
                            "hw": r.get("height_width_ratio"),
                            "wh": r.get("width_height_ratio"),
                            "source": r.get("source"),
                        }
                        for r in rej
                        if r.get("reject_reason") == "aspect_ratio_unlikely_phone"
                    ][:5],
                }
            )
        idx += 1
    cap.release()
    try:
        eng.shutdown()
    except Exception:
        pass
    return rows


def summarize_group(rows: List[dict], label: str) -> Dict[str, Any]:
    # rows where phone_near_wrist in reasons OR in_hand/possible/probable
    focus = [
        r
        for r in rows
        if any("phone_near_wrist" in str(x) for x in (r.get("phone_reasons") or []))
        or str(r.get("phone_state") or "")
        in ("phone_in_hand", "possible_phone_interaction", "probable_phone_interaction", "phone_near_person")
    ]
    if not focus:
        focus = [r for r in rows if r.get("n_dets", 0) > 0]
    vals = defaultdict(list)
    for r in focus:
        for d in r.get("detections") or []:
            for k in (
                "conf",
                "aspect_hw",
                "area_rel_frame",
                "area_rel_person",
                "area_rel_face",
                "dx_face_norm",
                "dy_face_norm",
                "near_dist_norm_person",
                "wrist_dist_min",
                "wrist_overlap_frac",
            ):
                if d.get(k) is not None:
                    vals[k].append(float(d[k]))
            vals["lateral_rate"].append(1.0 if d.get("lateral_to_face") else 0.0)
            vals["raised_rate"].append(1.0 if d.get("raised_to_face") else 0.0)
            vals["ear_zone_rate"].append(1.0 if d.get("in_ear_zone_assoc") else 0.0)
            vals["wrist_near_rate"].append(1.0 if d.get("wrist_near") else 0.0)
            vals["has_rejected_ar"].append(1.0 if d.get("rejected_ar_same_frame") else 0.0)

    def agg(xs):
        if not xs:
            return None
        a = np.array(xs, dtype=float)
        return {
            "n": int(len(a)),
            "mean": round(float(a.mean()), 4),
            "median": round(float(np.median(a)), 4),
            "p10": round(float(np.percentile(a, 10)), 4),
            "p90": round(float(np.percentile(a, 90)), 4),
        }

    return {
        "label": label,
        "n_focus_rows": len(focus),
        "phone_states": Counter(str(r.get("phone_state")) for r in focus),
        "metrics": {k: agg(v) for k, v in vals.items()},
        "examples": focus[:8],
    }


def main():
    setup()
    datasets = {
        "C_fone_rep2": [("all", 0.0, 99.0)],
        "C_fone_rep3": [("all", 0.0, 99.0)],
        "FoneGrande": [("all", 0.0, 99.0)],
        "P1-P5": [
            ("P1", 0.0, 11.5),
            ("P2", 11.5, 21.0),
            ("P3", 21.0, 23.0),
            ("P4", 23.0, 40.0),
            # P5 in this file is weak; still collect
            ("P5_legacy", 40.0, 44.2),
        ],
        "P5_idle_pickup": [("P5", 0.0, 99.0)],
        "E_mesa_uso": [
            ("E3", 43.5, 75.0),
            ("E4", 78.0, 100.5),
        ],
    }
    all_rows = {}
    for stem, phases in datasets.items():
        if not (INPUT / f"{stem}.mp4").is_file():
            print("MISSING", stem)
            continue
        print("=== sampling", stem)
        rows = sample_video(stem, phases, sample_hz=2.0)
        all_rows[stem] = rows
        (OUT / f"{stem}_diag_rows.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("  rows", len(rows), "promo", sum(1 for r in rows if r.get("phone_state") in (
            "phone_in_hand", "possible_phone_interaction", "probable_phone_interaction"
        )))

    # comparison groups
    c_fp = [r for r in all_rows.get("C_fone_rep2", []) if any("phone_near_wrist" in str(x) for x in (r.get("phone_reasons") or []))]
    if not c_fp:
        c_fp = [r for r in all_rows.get("C_fone_rep2", []) if r.get("phone_state") not in (None, "not_detected", "")]
    p1 = [r for r in all_rows.get("P1-P5", []) if r.get("phase") == "P1"]
    e3 = [r for r in all_rows.get("E_mesa_uso", []) if r.get("phase") == "E3"]

    groups = {
        "C_rep2_fp": summarize_group(c_fp, "C_fone_rep2 FP near_wrist"),
        "P1_true": summarize_group(p1, "P1 true phone at ear"),
        "E3_true": summarize_group(e3, "E3 true phone use (proxy for D)"),
    }
    (OUT / "COMPARE_GROUPS.json").write_text(json.dumps(groups, indent=2, ensure_ascii=False, default=str), encoding="utf-8")

    # printable table means
    keys = [
        "conf", "aspect_hw", "area_rel_person", "area_rel_face", "dx_face_norm", "dy_face_norm",
        "near_dist_norm_person", "wrist_dist_min", "lateral_rate", "raised_rate", "ear_zone_rate",
        "wrist_near_rate", "has_rejected_ar",
    ]
    print("\n=== METRIC MEANS ===")
    header = f"{'metric':22} | {'C_fp':>10} | {'P1':>10} | {'E3':>10}"
    print(header)
    for k in keys:
        vals = []
        for g in ("C_rep2_fp", "P1_true", "E3_true"):
            m = groups[g]["metrics"].get(k) or {}
            vals.append(m.get("mean"))
        print(f"{k:22} | {str(vals[0]):>10} | {str(vals[1]):>10} | {str(vals[2]):>10}")

    print("WROTE", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
