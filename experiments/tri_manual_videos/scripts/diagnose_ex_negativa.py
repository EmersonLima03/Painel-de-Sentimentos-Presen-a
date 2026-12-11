#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnóstico EX: EXseria vs EXnegativa — dump FER/frown/smoothing. Sem alterar app."""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRESENCA_ROOT = ROOT.parents[1]
INPUT = ROOT / "input"
OUTPUT = ROOT / "output" / "ex_diag"


def _faces(detector, frame):
    try:
        dets = detector.detect_detailed(frame)
    except Exception:
        dets = []
    return [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]


def run_video(path: Path, sample_hz: float = 2.0) -> List[Dict[str, Any]]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(path))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    every = max(1, int(round(fps / sample_hz)))
    rows = []
    idx = 0
    print(f"[ex] {path.name} fps={fps:.2f}")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            faces = _faces(detector, frame)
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
                track_id="ex-1",
                camera_id="ex-diag",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="ex-diag",
                frame=frame,
                matches=[{"confidence": 0.5} for _ in faces] or [{"confidence": 0.0}],
                boxes=faces,
                person_tracks=[person],
                now=t,
            )
            track = tracks[0] if tracks else {}
            expr = (track.get("expression") or {}) if isinstance(track, dict) else {}
            rows.append(
                {
                    "t": round(t, 3),
                    "raw_label": expr.get("raw_label"),
                    "normalized_state": expr.get("normalized_state"),
                    "confidence": expr.get("confidence"),
                    "smoothed_state": expr.get("smoothed_state"),
                    "is_conclusive": expr.get("is_conclusive"),
                    "status": expr.get("status"),
                    "frown_score": expr.get("frown_score"),
                    "frown_boost": expr.get("frown_boost"),
                    "smile_boost": expr.get("smile_boost"),
                    "smile_score": expr.get("smile_score"),
                    "sample_count": expr.get("sample_count"),
                    "reason": expr.get("reason"),
                    "reasons": expr.get("reasons"),
                    "provider": expr.get("provider"),
                    "probs": expr.get("probs") or expr.get("raw_probs"),
                }
            )
        idx += 1
    cap.release()
    return rows


def summarize(rows: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    frown = [float(r["frown_score"]) for r in rows if r.get("frown_score") is not None]
    conf = [float(r["confidence"]) for r in rows if r.get("confidence") is not None]
    raw = Counter(str(r.get("raw_label") or "?") for r in rows)
    norm = Counter(str(r.get("normalized_state") or "?") for r in rows)
    smooth = Counter(str(r.get("smoothed_state") or "?") for r in rows)
    boost = Counter(str(r.get("frown_boost") or "none") for r in rows)
    smile_b = Counter(str(r.get("smile_boost") or "none") for r in rows)

    def pct(xs, pred):
        if not xs:
            return 0.0
        return round(100.0 * sum(1 for x in xs if pred(x)) / len(xs), 1)

    return {
        "name": name,
        "n": len(rows),
        "frown_mean": round(float(np.mean(frown)), 4) if frown else None,
        "frown_min": round(min(frown), 4) if frown else None,
        "frown_max": round(max(frown), 4) if frown else None,
        "frown_p50": round(float(np.median(frown)), 4) if frown else None,
        "frown_p90": round(float(np.percentile(frown, 90)), 4) if frown else None,
        "frown_pct_ge_0_42": pct(frown, lambda v: v >= 0.42),
        "frown_pct_ge_0_48": pct(frown, lambda v: v >= 0.48),
        "frown_pct_ge_0_50": pct(frown, lambda v: v >= 0.50),
        "frown_pct_ge_0_55": pct(frown, lambda v: v >= 0.55),
        "conf_mean": round(float(np.mean(conf)), 4) if conf else None,
        "raw_counts": dict(raw),
        "normalized_counts": dict(norm),
        "smoothed_counts": dict(smooth),
        "frown_boost_counts": dict(boost),
        "smile_boost_counts": dict(smile_b),
        "pct_smoothed_negative": round(
            100.0
            * sum(1 for r in rows if "negative" in str(r.get("smoothed_state") or ""))
            / max(len(rows), 1),
            1,
        ),
        "pct_smoothed_neutral": round(
            100.0
            * sum(1 for r in rows if "neutral" in str(r.get("smoothed_state") or ""))
            / max(len(rows), 1),
            1,
        ),
        "pct_norm_negative": round(
            100.0
            * sum(1 for r in rows if str(r.get("normalized_state") or "") == "negative")
            / max(len(rows), 1),
            1,
        ),
        "pct_raw_fer_negative_classes": round(
            100.0
            * sum(
                1
                for r in rows
                if str(r.get("raw_label") or "").lower()
                in ("sad", "angry", "fear", "disgust", "negative")
            )
            / max(len(rows), 1),
            1,
        ),
    }


def main() -> int:
    sys.path.insert(0, str(PRESENCA_ROOT))
    os.chdir(PRESENCA_ROOT)
    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"
    OUTPUT.mkdir(parents=True, exist_ok=True)

    results = {}
    for name in ("EXseria.mp4", "EXnegativa.mp4"):
        vp = INPUT / name
        if not vp.is_file():
            print("MISSING", name)
            continue
        rows = run_video(vp, 2.0)
        results[name] = {"summary": summarize(rows, name), "samples": rows}
        (OUTPUT / f"{Path(name).stem}_samples.json").write_text(
            json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(json.dumps(results[name]["summary"], indent=2, ensure_ascii=False))

    # Separation analysis
    s = results.get("EXseria.mp4", {}).get("summary") or {}
    n = results.get("EXnegativa.mp4", {}).get("summary") or {}
    separation = {
        "frown_mean_gap": None
        if s.get("frown_mean") is None or n.get("frown_mean") is None
        else round(float(n["frown_mean"]) - float(s["frown_mean"]), 4),
        "frown_p90_gap": None
        if s.get("frown_p90") is None or n.get("frown_p90") is None
        else round(float(n["frown_p90"]) - float(s["frown_p90"]), 4),
        "seria_max_below_neg_p50": None
        if s.get("frown_max") is None or n.get("frown_p50") is None
        else bool(float(s["frown_max"]) < float(n["frown_p50"])),
        "safe_threshold_candidates": [],
    }
    # Find threshold T where seria almost never exceeds T but negativa often does
    if results.get("EXseria.mp4") and results.get("EXnegativa.mp4"):
        sf = [
            float(r["frown_score"])
            for r in results["EXseria.mp4"]["samples"]
            if r.get("frown_score") is not None
        ]
        nf = [
            float(r["frown_score"])
            for r in results["EXnegativa.mp4"]["samples"]
            if r.get("frown_score") is not None
        ]
        for t in [0.40, 0.42, 0.44, 0.46, 0.48, 0.50, 0.52, 0.55, 0.58, 0.60]:
            sp = 100.0 * sum(1 for v in sf if v >= t) / max(len(sf), 1)
            np_ = 100.0 * sum(1 for v in nf if v >= t) / max(len(nf), 1)
            separation["safe_threshold_candidates"].append(
                {
                    "thr": t,
                    "seria_pct_ge": round(sp, 1),
                    "negativa_pct_ge": round(np_, 1),
                    "safe_for_seria": sp <= 5.0,
                    "useful_for_negativa": np_ >= 40.0,
                }
            )

    out = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "summaries": {k: v["summary"] for k, v in results.items()},
        "separation": separation,
        "current_frown_boost_thresholds": {"primary": 0.50, "secondary": 0.48},
    }
    (OUTPUT / "EX_SERIA_VS_NEGATIVA_DIAG.json").write_text(
        json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("SEPARATION", json.dumps(separation, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
