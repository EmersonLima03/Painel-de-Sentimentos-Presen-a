#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validação oficial dos 6 vídeos novos — SOMENTE leitura do pipeline atual.
Não altera app/, config, thresholds.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output"
TAG = "new6_official"


def _setup() -> None:
    sys.path.insert(0, str(PRESENCA))
    os.chdir(PRESENCA)
    # limpa backend experimental se existir no ambiente
    os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"


def _faces(detector, frame):
    try:
        return [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in detector.detect_detailed(frame)]
    except Exception:
        return []


def _person_bbox(faces, shape):
    fh, fw = shape[:2]
    if faces:
        x, y, w, h = faces[0]
        px = max(0.0, x - 0.6 * w)
        py = max(0.0, y - 0.4 * h)
        pw = min(float(fw) - px, w * 2.4)
        ph = min(float(fh) - py, h * 3.8)
        return (px, py, max(pw, 40.0), max(ph, 80.0))
    return (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)


def _row(tr: Dict[str, Any], faces, phone_dbg, t: float, idx: int) -> Dict[str, Any]:
    phone = tr.get("phone") or {}
    occ = tr.get("face_occlusion") or {}
    hands = tr.get("hands") or {}
    hs = tr.get("head_state") or {}
    dr = tr.get("drowsiness") or {}
    va = tr.get("visual_attention") or {}
    ident = tr.get("identity") or {}
    obs = tr.get("observability") or {}
    ff = tr.get("facial_features") or {}
    q = tr.get("observation_quality") or {}
    pd = phone_dbg or tr.get("phone_detector") or {}

    raw_dets = []
    for key in ("detections", "raw_detections", "accepted_detections", "candidates"):
        v = pd.get(key) if isinstance(pd, dict) else None
        if isinstance(v, list) and v:
            raw_dets = v
            break
    rejected = pd.get("rejected_detections") if isinstance(pd, dict) else None

    return {
        "t": round(t, 3),
        "frame_idx": idx,
        "n_faces": len(faces),
        "face_bbox": faces[0] if faces else None,
        "person_track_id": tr.get("person_track_id") or tr.get("track_id"),
        "tracking_state": tr.get("tracking_state"),
        "track_confidence": tr.get("track_confidence"),
        "student_id": tr.get("student_id") or ident.get("student_id"),
        "identity_state": ident.get("identity_state"),
        "face_visible": ident.get("face_visible"),
        "identity_confidence": ident.get("confidence"),
        "body_detected": obs.get("body_detected"),
        "body_observable": obs.get("body_observable"),
        "face_observable": obs.get("face_observable"),
        "eyes_observable": obs.get("eyes_observable"),
        "quality_status": q.get("status"),
        "landmarks_status": ff.get("status"),
        "landmarks_quality": ff.get("landmarks_quality"),
        "ear": ff.get("average_eye_openness"),
        "yaw": ff.get("yaw"),
        "pitch": ff.get("pitch"),
        "head_state": hs.get("state") if isinstance(hs, dict) else hs,
        "head_reasons": list((hs or {}).get("reasons") or []) if isinstance(hs, dict) else [],
        "hands_state": hands.get("state") if isinstance(hands, dict) else hands,
        "occlusion_state": occ.get("state") if isinstance(occ, dict) else occ,
        "occlusion_duration": (occ or {}).get("duration_seconds") if isinstance(occ, dict) else None,
        "occlusion_reasons": list((occ or {}).get("reasons") or []) if isinstance(occ, dict) else [],
        "phone_state": phone.get("state"),
        "phone_status": phone.get("status"),
        "phone_confidence": phone.get("confidence"),
        "phone_reasons": list(phone.get("reasons") or []),
        "phone_duration": phone.get("duration_seconds"),
        "phone_bbox": phone.get("bbox") or phone.get("phone_bbox"),
        "drowsiness": dr.get("state") if isinstance(dr, dict) else dr,
        "drowsiness_duration": (dr or {}).get("duration_seconds") if isinstance(dr, dict) else None,
        "attention": va.get("state") if isinstance(va, dict) else va,
        "phone_dbg_keys": sorted(list(pd.keys())) if isinstance(pd, dict) else [],
        "raw_det_count": len(raw_dets) if isinstance(raw_dets, list) else 0,
        "raw_dets_sample": [
            {
                "conf": r.get("confidence") or r.get("conf"),
                "bbox": r.get("bbox") or r.get("xyxy"),
                "reason": r.get("reason") or r.get("label"),
                "class": r.get("class_name") or r.get("cls"),
            }
            for r in (raw_dets[:3] if isinstance(raw_dets, list) else [])
            if isinstance(r, dict)
        ],
        "rejected_sample": [
            {
                "reason": r.get("reason") or r.get("reject_reason"),
                "conf": r.get("confidence") or r.get("conf"),
            }
            for r in ((rejected or [])[:5] if isinstance(rejected, list) else [])
            if isinstance(r, dict)
        ],
    }


def run_one(stem: str, sample_hz: float = 2.0) -> Dict[str, Any]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import get_phone_detector_debug
    from app.vision.tracking_types import PersonTrack

    path = INPUT / f"{stem}.mp4"
    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    every = max(1, int(round(fps / sample_hz)))
    rows: List[Dict[str, Any]] = []
    idx = 0
    t0 = time.time()
    print(f"=== {stem} fps={fps:.2f} frames={n}")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            faces = _faces(detector, frame)
            pb = _person_bbox(faces, frame.shape)
            person = PersonTrack(
                track_id="new6-person-1",
                camera_id="new6-official",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="new6-official",
                frame=frame,
                matches=[{"confidence": 0.55, "student_id": "stu-gt", "full_name": "GT"}] if faces else [{"confidence": 0.0}],
                boxes=faces,
                person_tracks=[person],
                now=t,
            )
            try:
                phone_dbg = get_phone_detector_debug()
            except Exception:
                phone_dbg = None
            tr = tracks[0] if tracks else {}
            rows.append(_row(tr, faces, phone_dbg, t, idx))
            if len(rows) % 20 == 0:
                r = rows[-1]
                print(
                    f"  t={t:.1f} faces={r['n_faces']} phone={r['phone_state']} "
                    f"occ={r['occlusion_state']} head={r['head_state']} drow={r['drowsiness']} "
                    f"id={r['identity_state']} hands={r['hands_state']}"
                )
        idx += 1
    cap.release()
    try:
        eng.shutdown()
    except Exception:
        pass

    def cnt(key):
        return Counter(str(r.get(key) or "") for r in rows).most_common(8)

    promo = [
        r for r in rows
        if str(r.get("phone_state") or "") in (
            "phone_in_hand",
            "possible_phone_interaction",
            "probable_phone_interaction",
        )
    ]
    raised = [r for r in rows if any("raised" in str(x).lower() for x in (r.get("phone_reasons") or []))]
    heur = [r for r in rows if any("heuristic" in str(x).lower() for x in (r.get("phone_reasons") or []))]
    near = [r for r in rows if str(r.get("phone_state") or "") == "phone_near_person"]
    occ_pers = [r for r in rows if "persistent" in str(r.get("occlusion_state") or "")]
    first_occ = next((r["t"] for r in rows if str(r.get("occlusion_state") or "") not in ("", "none", "None")), None)
    first_pers = next((r["t"] for r in occ_pers), None)

    summary = {
        "stem": stem,
        "duration_s": round(n / fps, 2) if fps else None,
        "sample_count": len(rows),
        "wall_s": round(time.time() - t0, 2),
        "provider": getattr(settings, "expression_provider", None),
        "emotion_backend": getattr(settings, "expression_emotion_backend", None),
        "phone_conf_threshold": None,
        "counts": {
            "phone_state": cnt("phone_state"),
            "occlusion_state": cnt("occlusion_state"),
            "hands_state": cnt("hands_state"),
            "head_state": cnt("head_state"),
            "drowsiness": cnt("drowsiness"),
            "attention": cnt("attention"),
            "identity_state": cnt("identity_state"),
            "n_faces": cnt("n_faces"),
            "landmarks_status": cnt("landmarks_status"),
            "quality_status": cnt("quality_status"),
            "tracking_state": cnt("tracking_state"),
            "person_track_id": cnt("person_track_id"),
        },
        "phone_promo_count": len(promo),
        "phone_promo_times": [r["t"] for r in promo[:20]],
        "phone_near_count": len(near),
        "phone_raised_reason_hits": len(raised),
        "phone_heuristic_reason_hits": len(heur),
        "raw_det_any": sum(1 for r in rows if (r.get("raw_det_count") or 0) > 0),
        "first_occlusion_t": first_occ,
        "first_persistent_t": first_pers,
        "max_occlusion_duration": max((float(r.get("occlusion_duration") or 0) for r in rows), default=0),
        "zero_face_fraction": round(sum(1 for r in rows if int(r.get("n_faces") or 0) == 0) / max(len(rows), 1), 3),
    }
    out = {"meta": summary, "samples": rows}
    (OUT / f"{stem}_raw_{TAG}.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("WROTE", OUT / f"{stem}_raw_{TAG}.json", "promo=", len(promo), "near=", len(near))
    return summary


def main() -> int:
    _setup()
    stems = [
        "C_fone_rep2",
        "C_fone_rep3",
        "L_mao_parcial_rosto",
        "L_uma_mao_cobrindo_rosto",
        "K_duas_maos_cobrindo_rosto",
        "HEADDOWN_rosto_invisivel_corpo_presente",
    ]
    summaries = []
    for s in stems:
        summaries.append(run_one(s, sample_hz=2.0))
    (OUT / f"NEW6_OFFICIAL_SUMMARIES.json").write_text(
        json.dumps(summaries, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("DONE summaries ->", OUT / "NEW6_OFFICIAL_SUMMARIES.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
