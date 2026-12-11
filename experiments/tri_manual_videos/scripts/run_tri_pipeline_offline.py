#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Runner isolado TRI: MP4 completo → RealtimeAnalyticsEngine com config.tri.yaml.
NÃO modifica app/. Apenas observa e grava evidências em output/.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRESENCA_ROOT = ROOT.parents[1]
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"


def _ensure_path() -> None:
    p = str(PRESENCA_ROOT)
    if p not in sys.path:
        sys.path.insert(0, p)
    os.chdir(PRESENCA_ROOT)
    os.environ.setdefault("PRESENCA_CONFIG_OVERLAY", "config.tri.yaml")


def _face_boxes(detector, frame: np.ndarray) -> List[Tuple[float, float, float, float]]:
    try:
        dets = detector.detect_detailed(frame)
    except Exception:
        dets = []
    out = []
    for d in dets:
        x, y, w, h = d.bbox
        out.append((float(x), float(y), float(w), float(h)))
    return out


def _person_from_face(
    faces: List[Tuple[float, float, float, float]],
    frame_shape,
) -> Tuple[float, float, float, float]:
    fh, fw = frame_shape[:2]
    if faces:
        x, y, w, h = faces[0]
        px = max(0.0, x - 0.6 * w)
        py = max(0.0, y - 0.4 * h)
        pw = min(float(fw) - px, w * 2.4)
        ph = min(float(fh) - py, h * 3.8)
        return (px, py, max(pw, 40.0), max(ph, 80.0))
    return (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)


def _extract_state(track: Dict[str, Any], phone_dbg: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    hs = track.get("head_state") or {}
    occ = track.get("face_occlusion") or {}
    dr = track.get("drowsiness") or {}
    obs = track.get("observability") or {}
    phone = track.get("phone") or {}
    expr = track.get("expression") or {}
    pd = track.get("phone_detector") or phone_dbg or {}
    rejected = pd.get("rejected_detections") if isinstance(pd, dict) else None
    reasons_rej = []
    if isinstance(rejected, list):
        for r in rejected[:5]:
            if isinstance(r, dict):
                reasons_rej.append(str(r.get("reason") or r.get("reject_reason") or r))
            else:
                reasons_rej.append(str(r))
    return {
        "head_state": hs.get("state") if isinstance(hs, dict) else hs,
        "head_reasons": list((hs or {}).get("reasons") or []) if isinstance(hs, dict) else [],
        "head_confidence": (hs or {}).get("confidence") if isinstance(hs, dict) else None,
        "face_occlusion": occ.get("state") if isinstance(occ, dict) else occ,
        "occlusion_reasons": list((occ or {}).get("reasons") or []) if isinstance(occ, dict) else [],
        "drowsiness": dr.get("state") if isinstance(dr, dict) else dr,
        "drowsiness_reasons": list((dr or {}).get("reasons") or []) if isinstance(dr, dict) else [],
        "drowsiness_duration": (dr or {}).get("duration_seconds") if isinstance(dr, dict) else None,
        "eyes_observable": obs.get("eyes_observable") if isinstance(obs, dict) else None,
        "face_observable": obs.get("face_observable") if isinstance(obs, dict) else None,
        "phone_state": phone.get("state") if isinstance(phone, dict) else phone,
        "phone_reasons": list((phone or {}).get("reasons") or []) if isinstance(phone, dict) else [],
        "phone_duration": (phone or {}).get("duration_seconds") if isinstance(phone, dict) else None,
        "expression_smoothed": expr.get("smoothed_state") if isinstance(expr, dict) else None,
        "expression_normalized": expr.get("normalized_state") if isinstance(expr, dict) else None,
        "expression_confidence": expr.get("confidence") if isinstance(expr, dict) else None,
        "expression_status": expr.get("status") if isinstance(expr, dict) else None,
        "frown_boost": expr.get("frown_boost") if isinstance(expr, dict) else None,
        "rejected_reasons": reasons_rej,
    }


def run_video(video: Path, sample_hz: float, tag: str) -> Dict[str, Any]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import get_phone_detector_debug
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    print(
        f"[runner] provider={settings.expression_provider} "
        f"phone={settings.phone_yolo_enabled}/{settings.module_phone_mode}"
    )
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)

    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"não abriu vídeo: {video}")
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    sample_every = max(1, int(round(fps / max(sample_hz, 0.1))))

    samples: List[Dict[str, Any]] = []
    idx = 0
    t0_wall = time.time()
    print(f"[runner] {video.name} fps={fps:.2f} frames={n_frames} every={sample_every}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % sample_every == 0:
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
            phone_dbg = None
            try:
                phone_dbg = get_phone_detector_debug()
            except Exception:
                phone_dbg = None
            st = _extract_state(tracks[0] if tracks else {}, phone_dbg)
            row = {
                "frame_idx": idx,
                "t": round(t, 3),
                "dt": sample_every / fps,
                "n_faces": len(faces),
                **st,
            }
            samples.append(row)
            if len(samples) % 15 == 0:
                print(
                    f"  t={t:.1f}s head={st.get('head_state')} phone={st.get('phone_state')} "
                    f"drow={st.get('drowsiness')} expr={st.get('expression_smoothed')} faces={len(faces)}"
                )
        idx += 1
    cap.release()

    stem = video.stem
    suffix = f"_{tag}" if tag else ""
    json_path = OUTPUT_DIR / f"{stem}_raw{suffix}.json"
    csv_path = OUTPUT_DIR / f"{stem}_timeline{suffix}.csv"
    meta = {
        "video": str(video.resolve()),
        "stem": stem,
        "fps": fps,
        "frames": n_frames,
        "duration_s": round(n_frames / fps, 2) if fps else None,
        "sample_hz": sample_hz,
        "sample_count": len(samples),
        "wall_seconds": round(time.time() - t0_wall, 2),
        "settings_snapshot": {
            "expression_provider": getattr(settings, "expression_provider", None),
            "phone_yolo_enabled": getattr(settings, "phone_yolo_enabled", None),
            "phone_possible_after_seconds": getattr(settings, "phone_possible_after_seconds", None),
            "phone_probable_after_seconds": getattr(settings, "phone_probable_after_seconds", None),
            "expression_minimum_confidence_negative": getattr(
                settings, "expression_minimum_confidence_negative", None
            ),
            "drowsiness_possible_after_seconds": getattr(settings, "drowsiness_possible_after_seconds", None),
        },
    }
    json_path.write_text(
        json.dumps({"meta": meta, "samples": samples}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    fields = [
        "t",
        "frame_idx",
        "n_faces",
        "head_state",
        "head_reasons",
        "drowsiness",
        "drowsiness_reasons",
        "eyes_observable",
        "face_occlusion",
        "phone_state",
        "phone_reasons",
        "phone_duration",
        "expression_smoothed",
        "expression_normalized",
        "expression_confidence",
        "rejected_reasons",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for s in samples:
            row = dict(s)
            row["head_reasons"] = "|".join(s.get("head_reasons") or [])
            row["drowsiness_reasons"] = "|".join(s.get("drowsiness_reasons") or [])
            row["phone_reasons"] = "|".join(s.get("phone_reasons") or [])
            row["rejected_reasons"] = "|".join(s.get("rejected_reasons") or [])
            w.writerow(row)

    print(f"[runner] DONE {stem} samples={len(samples)} -> {json_path.name}")
    return {"meta": meta, "json": str(json_path), "csv": str(csv_path), "samples": samples}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True, help="nome do arquivo em input/ ou caminho")
    ap.add_argument("--sample-hz", type=float, default=2.0)
    ap.add_argument("--tag", type=str, default="")
    args = ap.parse_args()

    _ensure_path()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    vp = Path(args.video)
    if not vp.is_file():
        vp = INPUT_DIR / args.video
    if not vp.is_file():
        print(f"ERRO: vídeo ausente: {args.video}", file=sys.stderr)
        return 1

    run_video(vp, args.sample_hz, args.tag)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
