#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validação oficial P5_idle_pickup.mp4 — sem monkey-patch, sem alterar config."""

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

ROOT = Path(__file__).resolve().parents[1]
PRESENCA_ROOT = ROOT.parents[1]
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

INTER = {"phone_in_hand", "possible_phone_interaction", "probable_phone_interaction"}


def main() -> int:
    sys.path.insert(0, str(PRESENCA_ROOT))
    os.chdir(PRESENCA_ROOT)
    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import (
        get_phone_detector_debug,
        reset_ear_stability_for_tests,
        _PHONE_DETECT_HOLD_SECONDS,
    )
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    assert abs(float(settings.phone_yolo_conf_threshold) - 0.30) < 1e-6
    assert float(_PHONE_DETECT_HOLD_SECONDS) == 3.0

    video = INPUT_DIR / "P5_idle_pickup.mp4"
    reset_ear_stability_for_tests()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30)
    every = max(1, int(round(fps / 2.0)))  # 2 Hz
    rows: List[Dict[str, Any]] = []
    idx = 0
    t0 = time.time()
    print(f"[P5] fps={fps:.2f} conf={settings.phone_yolo_conf_threshold}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            try:
                dets = detector.detect_detailed(frame)
            except Exception:
                dets = []
            faces = [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]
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
                track_id="p5-1",
                camera_id="p5-off",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="p5-off",
                frame=frame,
                matches=[{"confidence": 0.5} for _ in faces] or [{"confidence": 0.0}],
                boxes=faces,
                person_tracks=[person],
                now=t,
            )
            track = tracks[0] if tracks else {}
            phone = (track.get("phone") or {}) if isinstance(track, dict) else {}
            dbg = get_phone_detector_debug() or {}
            dets_p = list(dbg.get("detections") or [])
            confs = [float(d.get("confidence") or 0) for d in dets_p]
            rows.append(
                {
                    "t": round(t, 3),
                    "state": phone.get("state") or "not_detected",
                    "reasons": list((phone or {}).get("reasons") or []),
                    "duration": (phone or {}).get("duration_seconds"),
                    "n": int(dbg.get("detections_count") or len(dets_p) or 0),
                    "hold": bool(dbg.get("detection_hold_active")),
                    "c": max(confs) if confs else None,
                }
            )
        idx += 1
    cap.release()
    print(f"[P5] samples={len(rows)} wall={time.time()-t0:.1f}s")

    def first(pred):
        for r in rows:
            if pred(r):
                return r["t"]
        return None

    first_in_hand = first(lambda r: r["state"] == "phone_in_hand")
    first_possible = first(lambda r: r["state"] == "possible_phone_interaction")
    first_probable = first(lambda r: r["state"] == "probable_phone_interaction")
    first_any_inter = first(lambda r: r["state"] in INTER)

    # Visual GT phases (from contact sheets / dense frames)
    phases = [
        ("idle_maos_longe", 0.0, 16.5, "near/presence; sem interação"),
        ("mao_no_tampo_sem_toque", 16.5, 36.5, "near ok; sem in_hand/possible/probable"),
        ("toque", 36.5, 38.5, "near; ainda sem in_hand obrigatório"),
        ("pegar_in_hand", 38.5, 43.5, "phone_in_hand"),
        ("manutencao_possible", 43.5, 50.5, "possible (timer ~5s)"),
        ("manutencao_probable", 50.5, 52.0, "probable se >=12s in_hand"),
    ]

    phase_results = []
    for name, a, b, expected in phases:
        sub = [r for r in rows if a <= r["t"] < b]
        if not sub:
            phase_results.append({"phase": name, "t": [a, b], "expected": expected, "observed": {}, "ok": None})
            continue
        counts = Counter(r["state"] for r in sub)
        inter_n = sum(1 for r in sub if r["state"] in INTER)
        in_hand_n = sum(1 for r in sub if r["state"] == "phone_in_hand")
        poss_n = sum(1 for r in sub if r["state"] == "possible_phone_interaction")
        prob_n = sum(1 for r in sub if r["state"] == "probable_phone_interaction")
        near_n = sum(1 for r in sub if r["state"] == "phone_near_person")
        fresh = sum(1 for r in sub if r["n"] > 0 and not r["hold"])
        hold_only = sum(1 for r in sub if r["hold"] and r["n"] == 0)
        dominant = counts.most_common(1)[0][0]
        # evaluate
        if name.startswith("idle") or name.startswith("mao_no_tampo"):
            ok = inter_n == 0 and in_hand_n == 0
            result = "PASSOU" if ok else "FALHOU"
        elif name == "toque":
            # interaction before lift is FP; near OK
            premature = sum(1 for r in sub if r["state"] in ("possible_phone_interaction", "probable_phone_interaction"))
            ok = premature == 0
            result = "PASSOU" if ok else "FALHOU"
        elif name == "pegar_in_hand":
            ok = in_hand_n + poss_n + prob_n >= len(sub) * 0.5
            result = "PASSOU" if ok else "FALHOU"
        elif name == "manutencao_possible":
            ok = poss_n + prob_n >= len(sub) * 0.4 or (first_possible is not None and first_possible < b)
            result = "PASSOU" if ok else "FALHOU"
        else:
            ok = prob_n > 0 or (first_probable is not None)
            # if maintenance shorter than 12s from first in_hand, N/A
            if first_in_hand is not None and (52.0 - first_in_hand) < 12.0:
                result = "NÃO APLICÁVEL" if not ok else "PASSOU"
            else:
                result = "PASSOU" if ok else "FALHOU"
        phase_results.append(
            {
                "phase": name,
                "t_start": a,
                "t_end": b,
                "expected": expected,
                "dominant": dominant,
                "state_counts": dict(counts),
                "pct_near": round(100 * near_n / len(sub), 1),
                "pct_in_hand": round(100 * in_hand_n / len(sub), 1),
                "pct_possible": round(100 * poss_n / len(sub), 1),
                "pct_probable": round(100 * prob_n / len(sub), 1),
                "pct_interaction": round(100 * inter_n / len(sub), 1),
                "pct_fresh": round(100 * fresh / len(sub), 1),
                "pct_hold_only": round(100 * hold_only / len(sub), 1),
                "result": result,
            }
        )

    # FP before pickup (visual pickup ~38.5)
    before = [r for r in rows if r["t"] < 38.5]
    fp_before = [r for r in before if r["state"] in INTER]
    # in_hand before pickup specifically
    fp_in_hand_before = [r for r in before if r["state"] == "phone_in_hand"]
    fp_possible_before = [r for r in before if r["state"] in ("possible_phone_interaction", "probable_phone_interaction")]

    payload = {
        "video": str(video),
        "duration_s": 52.19,
        "sample_hz": 2.0,
        "visual_gt": {
            "idle_hands_away": [0.0, 16.5],
            "hand_on_desk_no_touch": [16.5, 36.5],
            "touch": [36.5, 38.5],
            "pickup_in_hand": [38.5, 50.5],
            "put_down": [51.5, 52.2],
            "notes": "Idle claro 0-16s; mão no tampo sem tocar 17-36s; toque ~36.5-38; lift ~38.5; put down ~52s",
        },
        "first_timestamps": {
            "phone_in_hand": first_in_hand,
            "possible": first_possible,
            "probable": first_probable,
            "any_interaction": first_any_inter,
        },
        "timers_config": {
            "possible_after_seconds": getattr(settings, "phone_possible_after_seconds", 5),
            "probable_after_seconds": getattr(settings, "phone_probable_after_seconds", 12),
        },
        "fp_before_pickup": {
            "any_interaction_frames": len(fp_before),
            "in_hand_frames": len(fp_in_hand_before),
            "possible_probable_frames": len(fp_possible_before),
            "samples": fp_before[:20],
        },
        "phases": phase_results,
        "samples": rows,
    }
    out = OUTPUT_DIR / "P5_OFFICIAL_VALIDATION.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("first_timestamps", "fp_before_pickup", "phases")}, indent=2, ensure_ascii=False))
    print("wrote", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
