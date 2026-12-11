#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regressão oficial T5 — SEM monkey-patch.
Usa config.tri.yaml + código oficial (_torso_roi / conf 0.30).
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
PRESENCA_ROOT = ROOT.parents[1]
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"

NEAR_OK = {
    "phone_near_person",
    "phone_visible",
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}
INTERACTION = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}
STATE_RANK = {
    "not_detected": 0,
    "phone_visible": 1,
    "phone_near_person": 2,
    "phone_in_hand": 3,
    "possible_phone_interaction": 4,
    "probable_phone_interaction": 5,
}


def _ensure() -> None:
    p = str(PRESENCA_ROOT)
    if p not in sys.path:
        sys.path.insert(0, p)
    os.chdir(PRESENCA_ROOT)
    os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"


def _faces(detector, frame):
    try:
        dets = detector.detect_detailed(frame)
    except Exception:
        dets = []
    return [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]


def _person(faces, shape):
    fh, fw = shape[:2]
    if faces:
        x, y, w, h = faces[0]
        px = max(0.0, x - 0.6 * w)
        py = max(0.0, y - 0.4 * h)
        pw = min(float(fw) - px, w * 2.4)
        ph = min(float(fh) - py, h * 3.8)
        return (px, py, max(pw, 40.0), max(ph, 80.0))
    return (fw * 0.15, fh * 0.05, fw * 0.7, fh * 0.95)


def run_video(video: Path, sample_hz: float) -> List[Dict[str, Any]]:
    from app.config import reload_settings, get_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import (
        get_phone_detector_debug,
        reset_ear_stability_for_tests,
        _torso_roi,
        _PHONE_DETECT_HOLD_SECONDS,
    )
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    conf = float(settings.phone_yolo_conf_threshold)
    torso = float(settings.phone_yolo_torso_conf_threshold)
    # sanity: oficial T5
    assert abs(conf - 0.30) < 1e-6, f"conf oficial inesperada: {conf}"
    assert abs(torso - 0.30) < 1e-6, f"torso conf inesperada: {torso}"
    assert float(_PHONE_DETECT_HOLD_SECONDS) == 3.0
    # ROI expanded check
    tx, ty, tw, th = _torso_roi((0.0, 0.0, 100.0, 100.0))
    assert (tx, ty, tw, th) == (-15, 8, 130, 105), (tx, ty, tw, th)

    reset_ear_stability_for_tests()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    every = max(1, int(round(fps / sample_hz)))
    rows = []
    idx = 0
    print(f"  [OFFICIAL] {video.name} conf={conf} hold={_PHONE_DETECT_HOLD_SECONDS} hz={sample_hz}")
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            faces = _faces(detector, frame)
            pb = _person(faces, frame.shape)
            person = PersonTrack(
                track_id="off-t5-1",
                camera_id="off-t5",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="off-t5",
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
            confs = [float(d.get("confidence") or 0) for d in dets]
            rows.append(
                {
                    "t": round(t, 3),
                    "phone_state": phone.get("state") or "not_detected",
                    "detections_count": int(dbg.get("detections_count") or len(dets) or 0),
                    "hold": bool(dbg.get("detection_hold_active")),
                    "det_conf_max": max(confs) if confs else None,
                }
            )
        idx += 1
    cap.release()
    return rows


def summarize(rows: List[Dict[str, Any]], t0=None, t1=None) -> Dict[str, Any]:
    sub = rows if t0 is None else [r for r in rows if t0 <= r["t"] < t1]
    n = len(sub)
    if not n:
        return {"frames": 0}
    states = Counter(r["phone_state"] for r in sub)
    fresh = sum(1 for r in sub if r["detections_count"] > 0 and not r["hold"])
    hold_only = sum(1 for r in sub if r["hold"] and r["detections_count"] == 0)
    near = sum(1 for r in sub if r["phone_state"] in NEAR_OK)
    inter = sum(1 for r in sub if r["phone_state"] in INTERACTION)
    max_state = max(states.keys(), key=lambda s: STATE_RANK.get(s, -1))
    return {
        "frames": n,
        "state_counts": dict(states),
        "max_state": max_state,
        "pct_fresh_detection": round(100.0 * fresh / n, 1),
        "pct_hold_only": round(100.0 * hold_only / n, 1),
        "pct_near_or_better": round(100.0 * near / n, 1),
        "pct_interaction": round(100.0 * inter / n, 1),
        "pct_detection": round(
            100.0 * sum(1 for r in sub if r["detections_count"] > 0) / n, 1
        ),
    }


def main() -> int:
    _ensure()
    videos = {
        "P1-P5.mp4": 2.0,
        "E_mesa_uso.mp4": 1.0,
        "FoneGrande.mp4": 2.0,
        "F_digitando.mp4": 1.0,
        "Iperfil.mp4": 2.0,
        "EXseria.mp4": 2.0,
        "EXnegativa.mp4": 2.0,
    }
    all_rows = {}
    for name, hz in videos.items():
        vp = INPUT_DIR / name
        if not vp.is_file():
            print("SKIP", name)
            continue
        all_rows[name] = run_video(vp, hz)
        s = summarize(all_rows[name])
        print(f"    -> {s['max_state']} near={s['pct_near_or_better']}% inter={s['pct_interaction']}% fresh={s['pct_fresh_detection']}%")

    phases = {
        "P1": summarize(all_rows["P1-P5.mp4"], 0.0, 11.5),
        "P2": summarize(all_rows["P1-P5.mp4"], 11.5, 21.0),
        "P3": summarize(all_rows["P1-P5.mp4"], 21.0, 23.0),
        "P4": summarize(all_rows["P1-P5.mp4"], 23.0, 40.0),
        "E1": summarize(all_rows["E_mesa_uso.mp4"], 0.0, 36.0),
        "E2": summarize(all_rows["E_mesa_uso.mp4"], 36.0, 43.5),
        "E3": summarize(all_rows["E_mesa_uso.mp4"], 43.5, 75.0),
        "E4": summarize(all_rows["E_mesa_uso.mp4"], 75.0, 100.4),
        "C": summarize(all_rows["FoneGrande.mp4"]),
    }
    negatives = {}
    for name in ("F_digitando.mp4", "Iperfil.mp4", "EXseria.mp4", "EXnegativa.mp4", "FoneGrande.mp4"):
        negatives[name] = summarize(all_rows[name])

    # Experimental reference (from prior JSON if present)
    exp_path = OUTPUT_DIR / "T5_REGRESSION_BASELINE_VS_T5.json"
    exp_phases = {}
    if exp_path.is_file():
        exp = json.loads(exp_path.read_text(encoding="utf-8"))
        exp_phases = (exp.get("phases") or {}).get("T5") or {}

    def close(a, b, tol=8.0):
        if a is None or b is None:
            return False
        return abs(float(a) - float(b)) <= tol

    compare = []
    ok_match = True
    for key in ("P1", "P2", "P3", "P4", "E1", "E2", "E3", "E4"):
        off = phases[key]
        ex = exp_phases.get(key) or {}
        match = True
        notes = []
        if key == "P4":
            if off.get("pct_fresh_detection", 0) < 70 or off.get("pct_near_or_better", 0) < 80:
                match = False
                notes.append("P4 abaixo do critério")
            if ex and not close(off.get("pct_near_or_better"), ex.get("pct_near_or_better"), 5):
                notes.append("near diverge do experimento")
                match = False
            if ex and not close(off.get("pct_fresh_detection"), ex.get("pct_fresh_detection"), 10):
                notes.append("fresh diverge do experimento")
                match = False
        elif key in ("E1", "E2", "E4"):
            if off.get("pct_interaction", 1) > 0:
                match = False
                notes.append("interação indevida")
            if off.get("pct_near_or_better", 0) < 80:
                match = False
                notes.append("near baixo")
        elif key in ("P1", "P2", "P3", "E3"):
            score = max(off.get("pct_interaction", 0), off.get("pct_near_or_better", 0))
            if score < 60:
                match = False
                notes.append("positivo degradado")
        if not match:
            ok_match = False
        compare.append(
            {
                "scenario": key,
                "experimental": {
                    "near": ex.get("pct_near_or_better"),
                    "inter": ex.get("pct_interaction"),
                    "fresh": ex.get("pct_fresh_detection"),
                    "max": ex.get("max_state"),
                },
                "official": {
                    "near": off.get("pct_near_or_better"),
                    "inter": off.get("pct_interaction"),
                    "fresh": off.get("pct_fresh_detection"),
                    "max": off.get("max_state"),
                    "hold_only": off.get("pct_hold_only"),
                    "states": off.get("state_counts"),
                },
                "match_experiment": match,
                "notes": notes,
            }
        )

    c = phases["C"]
    c_ok = c.get("pct_interaction", 1) == 0
    if not c_ok:
        ok_match = False

    neg_ok = True
    neg_rows = []
    for name, s in negatives.items():
        if name == "FoneGrande.mp4":
            acceptable = s.get("pct_interaction", 1) == 0
        else:
            acceptable = s.get("pct_near_or_better", 1) == 0 and s.get("pct_detection", 1) == 0
        if not acceptable:
            neg_ok = False
            ok_match = False
        neg_rows.append(
            {
                "video": name,
                "detection_pct": s.get("pct_detection"),
                "interaction_pct": s.get("pct_interaction"),
                "max_state": s.get("max_state"),
                "acceptable": acceptable,
            }
        )

    p4 = phases["P4"]
    verdicts = {
        "T5_aplicado_oficialmente": "SIM",
        "P4_fechado": "SIM"
        if p4.get("pct_near_or_better", 0) >= 80 and p4.get("pct_fresh_detection", 0) >= 70
        else "NÃO",
        "E1_fechado": "SIM"
        if phases["E1"].get("pct_near_or_better", 0) >= 80 and phases["E1"].get("pct_interaction", 1) == 0
        else "NÃO",
        "E2_fechado": "SIM"
        if phases["E2"].get("pct_near_or_better", 0) >= 80 and phases["E2"].get("pct_interaction", 1) == 0
        else "NÃO",
        "P1_P3_preservados": "SIM"
        if all(
            max(phases[k].get("pct_interaction", 0), phases[k].get("pct_near_or_better", 0)) >= 60
            for k in ("P1", "P2", "P3")
        )
        else "NÃO",
        "E3_E4_preservados": "SIM"
        if phases["E3"].get("pct_interaction", 0) >= 60
        and phases["E4"].get("pct_near_or_better", 0) >= 80
        and phases["E4"].get("pct_interaction", 1) == 0
        else "NÃO",
        "C_preservado": "SIM" if c_ok else "NÃO",
        "novos_falsos_positivos": "NÃO" if neg_ok else "SIM",
        "reproduz_experimento": "SIM" if ok_match else "NÃO",
    }
    can_keep = all(
        verdicts[k] == "SIM"
        for k in (
            "P4_fechado",
            "E1_fechado",
            "E2_fechado",
            "P1_P3_preservados",
            "E3_E4_preservados",
            "C_preservado",
            "reproduz_experimento",
        )
    ) and verdicts["novos_falsos_positivos"] == "NÃO"
    verdicts["configuracao_pode_permanecer"] = "SIM" if can_keep else "NÃO"
    verdicts["regressao_em_positivo"] = "NÃO" if can_keep else "SIM"

    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "mode": "official_no_monkey_patch",
        "phases": phases,
        "compare_exp_vs_official": compare,
        "negatives": neg_rows,
        "verdicts": verdicts,
        "settings_snapshot": {
            "conf": 0.30,
            "torso_conf": 0.30,
            "hold": 3.0,
            "roi": "expanded_desk",
        },
    }
    out = OUTPUT_DIR / "T5_OFFICIAL_REGRESSION.json"
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[done]", verdicts)
    return 0 if can_keep else 2


if __name__ == "__main__":
    raise SystemExit(main())
