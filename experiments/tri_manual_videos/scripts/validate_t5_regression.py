#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Regressão definitiva BASELINE vs T5 (experimental em memória).
NÃO altera config.tri.yaml nem ROI oficial no código.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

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
    return [(float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3])) for d in dets]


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


def roi_torso_expanded_desk(person):
    px, py, pw, ph = person
    return (
        int(px - pw * 0.15),
        int(py + ph * 0.08),
        max(16, int(pw * 1.30)),
        max(16, int(ph * 1.05)),
    )


def _apply_roi(phone_yolo_mod, mode: str, orig: Dict[str, Callable]) -> None:
    if mode == "baseline":
        phone_yolo_mod._torso_roi = orig["torso"]
        phone_yolo_mod._upper_phone_roi = orig["upper"]
    else:
        phone_yolo_mod._torso_roi = roi_torso_expanded_desk
        phone_yolo_mod._upper_phone_roi = orig["upper"]


def run_config(
    *,
    video: Path,
    conf: float,
    roi_mode: str,
    sample_hz: float,
    phone_yolo_mod,
    orig_rois: Dict[str, Callable],
    label: str,
) -> Dict[str, Any]:
    from app.config import reload_settings, get_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.phone_yolo import get_phone_detector_debug, reset_ear_stability_for_tests
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    for s in (settings, get_settings()):
        object.__setattr__(s, "phone_yolo_conf_threshold", float(conf))
        object.__setattr__(s, "phone_yolo_torso_conf_threshold", float(conf))

    reset_ear_stability_for_tests()
    _apply_roi(phone_yolo_mod, roi_mode, orig_rois)

    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    every = max(1, int(round(fps / sample_hz)))
    rows: List[Dict[str, Any]] = []
    idx = 0
    t0 = time.time()
    print(f"  [{label}] {video.name} conf={conf} roi={roi_mode} hz={sample_hz}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            faces = _face_boxes(detector, frame)
            pb = _person_from_face(faces, frame.shape)
            person = PersonTrack(
                track_id="t5val-person-1",
                camera_id="t5val-offline",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="t5val-offline",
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
            confs = [float(d.get("confidence") or 0) for d in dets]
            rows.append(
                {
                    "t": round(t, 3),
                    "frame_idx": idx,
                    "phone_state": phone.get("state") or "not_detected",
                    "phone_reasons": list((phone or {}).get("reasons") or []),
                    "detections_count": int(dbg.get("detections_count") or len(dets) or 0),
                    "hold": bool(dbg.get("detection_hold_active")),
                    "det_conf": (sum(confs) / len(confs)) if confs else None,
                    "det_conf_max": max(confs) if confs else None,
                    "bboxes": [d.get("bbox") for d in dets[:3]],
                    "sources": sorted({str(d.get("source") or "?") for d in dets}),
                    "rejected_count": len(rejs),
                    "rejected_reasons": [
                        str(r.get("reject_reason") or r.get("reason") or "?") for r in rejs[:5]
                    ],
                    "rejected_confs": [float(r.get("confidence") or 0) for r in rejs[:5]],
                }
            )
        idx += 1
    cap.release()
    _apply_roi(phone_yolo_mod, "baseline", orig_rois)
    return {
        "label": label,
        "video": video.name,
        "conf": conf,
        "roi_mode": roi_mode,
        "sample_hz": sample_hz,
        "wall_s": round(time.time() - t0, 2),
        "n": len(rows),
        "rows": rows,
    }


def summarize_rows(rows: List[Dict[str, Any]], t0: Optional[float] = None, t1: Optional[float] = None) -> Dict[str, Any]:
    sub = rows
    if t0 is not None and t1 is not None:
        sub = [r for r in rows if t0 <= float(r["t"]) < t1]
    n = len(sub)
    if n == 0:
        return {"frames": 0}
    states = Counter(r["phone_state"] for r in sub)
    det = sum(1 for r in sub if int(r["detections_count"] or 0) > 0)
    hold_only = sum(1 for r in sub if r["hold"] and int(r["detections_count"] or 0) == 0)
    fresh = sum(1 for r in sub if int(r["detections_count"] or 0) > 0 and not r["hold"])
    near = sum(1 for r in sub if r["phone_state"] in NEAR_OK)
    inter = sum(1 for r in sub if r["phone_state"] in INTERACTION)
    in_hand = sum(1 for r in sub if r["phone_state"] == "phone_in_hand")
    confs = [float(r["det_conf_max"]) for r in sub if r["det_conf_max"] is not None]
    max_state = max(states.keys(), key=lambda s: STATE_RANK.get(s or "", -1)) if states else "not_detected"

    # runs of interaction / detection
    def max_run(pred):
        best = cur = 0
        for r in sub:
            if pred(r):
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        return best

    return {
        "frames": n,
        "state_counts": dict(states),
        "max_state": max_state,
        "pct_detection": round(100.0 * det / n, 1),
        "pct_fresh_detection": round(100.0 * fresh / n, 1),
        "pct_hold_only": round(100.0 * hold_only / n, 1),
        "pct_near_or_better": round(100.0 * near / n, 1),
        "pct_interaction": round(100.0 * inter / n, 1),
        "pct_in_hand": round(100.0 * in_hand / n, 1),
        "conf_mean": round(sum(confs) / len(confs), 4) if confs else None,
        "conf_min": round(min(confs), 4) if confs else None,
        "conf_max": round(max(confs), 4) if confs else None,
        "max_interaction_run_frames": max_run(lambda r: r["phone_state"] in INTERACTION),
        "max_detection_run_frames": max_run(lambda r: int(r["detections_count"] or 0) > 0),
        "sample_hz_assumed": None,
    }


def fp_episodes(rows: List[Dict[str, Any]], sample_dt: float) -> List[Dict[str, Any]]:
    """Episódios contínuos com detecção ou estado != not_detected."""
    eps = []
    cur = None
    for r in rows:
        active = int(r["detections_count"] or 0) > 0 or (
            r["phone_state"] not in (None, "not_detected", "")
        )
        if active:
            if cur is None:
                cur = {
                    "t_start": r["t"],
                    "t_end": r["t"],
                    "n_frames": 1,
                    "states": Counter([r["phone_state"]]),
                    "confs": [r["det_conf_max"]] if r["det_conf_max"] is not None else [],
                    "bboxes": list(r.get("bboxes") or []),
                    "reasons": list(r.get("phone_reasons") or []),
                    "sources": list(r.get("sources") or []),
                }
            else:
                cur["t_end"] = r["t"]
                cur["n_frames"] += 1
                cur["states"][r["phone_state"]] += 1
                if r["det_conf_max"] is not None:
                    cur["confs"].append(r["det_conf_max"])
                if r.get("bboxes"):
                    cur["bboxes"] = list(r["bboxes"])
                if r.get("phone_reasons"):
                    cur["reasons"] = list(r["phone_reasons"])
                for s in r.get("sources") or []:
                    if s not in cur["sources"]:
                        cur["sources"].append(s)
        elif cur is not None:
            cur["duration_s"] = round(
                (cur["t_end"] - cur["t_start"]) + sample_dt, 2
            )
            cur["persistent"] = cur["n_frames"] >= 3 or cur["duration_s"] >= 1.5
            cur["max_state"] = max(
                cur["states"].keys(), key=lambda s: STATE_RANK.get(s or "", -1)
            )
            cur["conf_max"] = max(cur["confs"]) if cur["confs"] else None
            cur["states"] = dict(cur["states"])
            eps.append(cur)
            cur = None
    if cur is not None:
        cur["duration_s"] = round((cur["t_end"] - cur["t_start"]) + sample_dt, 2)
        cur["persistent"] = cur["n_frames"] >= 3 or cur["duration_s"] >= 1.5
        cur["max_state"] = max(
            cur["states"].keys(), key=lambda s: STATE_RANK.get(s or "", -1)
        )
        cur["conf_max"] = max(cur["confs"]) if cur["confs"] else None
        cur["states"] = dict(cur["states"])
        eps.append(cur)
    return eps


def phase_slice(rows, t0, t1):
    return [r for r in rows if t0 <= float(r["t"]) < t1]


def main() -> int:
    _ensure_path()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    import app.vision.phone_yolo as phone_yolo_mod

    orig_rois = {
        "torso": phone_yolo_mod._torso_roi,
        "upper": phone_yolo_mod._upper_phone_roi,
    }

    videos = {
        "P1-P5.mp4": {"hz": 2.0, "has_phone": True, "role": "P"},
        "E_mesa_uso.mp4": {"hz": 1.0, "has_phone": True, "role": "E"},
        "FoneGrande.mp4": {"hz": 2.0, "has_phone": False, "role": "C", "note": "fone over-ear, sem celular"},
        "F_digitando.mp4": {"hz": 1.0, "has_phone": False, "role": "F_neg", "note": "digitação, sem celular"},
        "Iperfil.mp4": {"hz": 2.0, "has_phone": False, "role": "I_neg", "note": "perfil, sem celular"},
        "EXseria.mp4": {"hz": 2.0, "has_phone": False, "role": "EX_neg", "note": "expressão, sem celular"},
        "EXnegativa.mp4": {"hz": 2.0, "has_phone": False, "role": "EX_neg", "note": "expressão, sem celular"},
    }

    configs = {
        "BASELINE": {"conf": 0.42, "roi": "baseline"},
        "T5": {"conf": 0.30, "roi": "expanded_desk"},
    }

    runs: Dict[str, Dict[str, Any]] = {}
    for vname, meta in videos.items():
        vp = INPUT_DIR / vname
        if not vp.is_file():
            print(f"SKIP missing {vname}")
            continue
        runs[vname] = {"meta": meta, "configs": {}}
        for cname, cfg in configs.items():
            out = run_config(
                video=vp,
                conf=cfg["conf"],
                roi_mode=cfg["roi"],
                sample_hz=meta["hz"],
                phone_yolo_mod=phone_yolo_mod,
                orig_rois=orig_rois,
                label=f"{cname}/{vname}",
            )
            dt = 1.0 / meta["hz"]
            summary = summarize_rows(out["rows"])
            summary["sample_dt"] = dt
            eps = fp_episodes(out["rows"], dt) if not meta["has_phone"] else []
            inter_frames = sum(1 for r in out["rows"] if r["phone_state"] in INTERACTION)
            runs[vname]["configs"][cname] = {
                "summary": summary,
                "episodes_non_not_detected": eps,
                "interaction_frames": inter_frames,
                "n_samples": out["n"],
                "wall_s": out["wall_s"],
                "samples_compact": [
                    {
                        "t": r["t"],
                        "state": r["phone_state"],
                        "n": r["detections_count"],
                        "hold": r["hold"],
                        "c": r["det_conf_max"],
                        "src": r["sources"],
                        "reasons": r["phone_reasons"],
                        "bbox": (r["bboxes"][0] if r["bboxes"] else None),
                    }
                    for r in out["rows"]
                ],
            }
            print(
                f"    -> max={summary['max_state']} det={summary['pct_detection']}% "
                f"inter={summary['pct_interaction']}% near={summary['pct_near_or_better']}%"
            )

    # Scenario verdicts
    p = runs.get("P1-P5.mp4", {}).get("configs", {})
    e = runs.get("E_mesa_uso.mp4", {}).get("configs", {})
    c = runs.get("FoneGrande.mp4", {}).get("configs", {})

    def scen(cfg_name, video, t0, t1):
        rows = runs[video]["configs"][cfg_name]["samples_compact"]
        # rebuild minimal for summarize - use samples
        fake = [
            {
                "t": r["t"],
                "phone_state": r["state"],
                "detections_count": r["n"],
                "hold": r["hold"],
                "det_conf_max": r["c"],
            }
            for r in rows
        ]
        return summarize_rows(fake, t0, t1)

    phases = {}
    if p:
        for name in ("BASELINE", "T5"):
            phases[name] = {
                "P1": scen(name, "P1-P5.mp4", 0.0, 11.5),
                "P2": scen(name, "P1-P5.mp4", 11.5, 21.0),
                "P3": scen(name, "P1-P5.mp4", 21.0, 23.0),
                "P4": scen(name, "P1-P5.mp4", 23.0, 40.0),
            }
    if e:
        for name in ("BASELINE", "T5"):
            phases.setdefault(name, {})
            phases[name].update(
                {
                    "E1": scen(name, "E_mesa_uso.mp4", 0.0, 36.0),
                    "E2": scen(name, "E_mesa_uso.mp4", 36.0, 43.5),
                    "E3": scen(name, "E_mesa_uso.mp4", 43.5, 75.0),
                    "E4": scen(name, "E_mesa_uso.mp4", 75.0, 100.4),
                }
            )

    # Acceptance checks
    t5p4 = phases.get("T5", {}).get("P4", {})
    t5e1 = phases.get("T5", {}).get("E1", {})
    bl_e1 = phases.get("BASELINE", {}).get("E1", {})
    t5c = (c.get("T5") or {}).get("summary", {})
    bl_c = (c.get("BASELINE") or {}).get("summary", {})

    p4_pass = (
        t5p4.get("pct_near_or_better", 0) >= 80
        and t5p4.get("pct_fresh_detection", 0) >= 70
        and t5p4.get("pct_hold_only", 100) <= 10
    )
    e1_ok = (
        t5e1.get("max_state") == "phone_near_person"
        and t5e1.get("pct_interaction", 100) == 0
        and t5e1.get("pct_in_hand", 100) == 0
        and bl_e1.get("max_state") in ("not_detected", "phone_visible", "phone_near_person")
    )
    # semantic improve: baseline not_detected -> T5 near
    e1_improved = (
        bl_e1.get("pct_near_or_better", 0) < 20
        and t5e1.get("pct_near_or_better", 0) >= 80
        and t5e1.get("pct_interaction", 0) == 0
    )

    def preserved(phase_key, thr=60):
        bl = phases.get("BASELINE", {}).get(phase_key, {})
        t5 = phases.get("T5", {}).get(phase_key, {})
        # for P1-P3/E3 use interaction or near
        bl_v = max(bl.get("pct_interaction", 0), bl.get("pct_near_or_better", 0))
        t5_v = max(t5.get("pct_interaction", 0), t5.get("pct_near_or_better", 0))
        return t5_v >= thr and t5_v + 5 >= min(bl_v, 100) * 0.85

    c_ok = t5c.get("pct_interaction", 100) == 0 and t5c.get("pct_in_hand", 100) == 0

    # Negatives: relevant persistent FP = interaction OR near lasting >=3 frames on no-phone videos
    # For C, near alone may be ok if not interaction; user said near without interaction OK for C
    # For true no-phone (F, I, EX): any phone_near / visible / interaction is FP; persistent if >=3 frames
    neg_videos = [v for v, m in videos.items() if not m["has_phone"]]
    relevant_fp = False
    neg_table = []
    for v in neg_videos:
        bl = runs[v]["configs"]["BASELINE"]
        t5 = runs[v]["configs"]["T5"]
        role = videos[v]["role"]
        bl_det = sum(1 for r in bl["samples_compact"] if (r["n"] or 0) > 0)
        t5_det = sum(1 for r in t5["samples_compact"] if (r["n"] or 0) > 0)
        t5_inter = t5["interaction_frames"]
        bl_inter = bl["interaction_frames"]
        t5_max = t5["summary"]["max_state"]
        # duration of max non-nd state
        eps = t5["episodes_non_not_detected"]
        persistent_eps = [e for e in eps if e.get("persistent")]
        inter_eps = [e for e in eps if e.get("max_state") in INTERACTION]
        if role == "C":
            # acceptable if no interaction; near/detection alone OK
            acceptable = t5_inter == 0
            if not acceptable:
                relevant_fp = True
        else:
            # true negatives: persistent near/visible/interaction is relevant FP
            has_persist_phone_state = any(
                e.get("max_state") in NEAR_OK and e.get("persistent") for e in eps
            )
            has_inter = t5_inter > 0
            acceptable = not has_persist_phone_state and not has_inter
            # single-frame raw det without state escalation: still note but acceptable
            if has_persist_phone_state or has_inter:
                relevant_fp = True
        neg_table.append(
            {
                "video": v,
                "role": role,
                "baseline_phone_detections": bl_det,
                "t5_phone_detections": t5_det,
                "baseline_interaction_frames": bl_inter,
                "t5_interaction_frames": t5_inter,
                "baseline_max_state": bl["summary"]["max_state"],
                "t5_max_state": t5_max,
                "t5_persistent_episodes": len(persistent_eps),
                "t5_interaction_episodes": len(inter_eps),
                "t5_longest_episode_s": max((e["duration_s"] for e in eps), default=0),
                "acceptable": acceptable,
                "episodes_t5": persistent_eps[:5],
            }
        )

    verdicts = {
        "P4_T5": "PASSOU" if p4_pass else "FALHOU",
        "E1_melhorou_semanticamente": "SIM" if e1_improved else "NÃO",
        "P1_preservado": "SIM" if preserved("P1") else "NÃO",
        "P2_preservado": "SIM" if preserved("P2") else "NÃO",
        "P3_preservado": "SIM" if preserved("P3", thr=40) else "NÃO",
        "E3_preservado": "SIM" if preserved("E3") else "NÃO",
        "E4_preservado": "SIM"
        if phases.get("T5", {}).get("E4", {}).get("pct_near_or_better", 0) >= 50
        else "NÃO",
        "C_continua_corrigido": "SIM" if c_ok else "NÃO",
        "novos_falsos_positivos_relevantes": "SIM" if relevant_fp else "NÃO",
    }
    can_official = all(
        [
            verdicts["P4_T5"] == "PASSOU",
            verdicts["E1_melhorou_semanticamente"] == "SIM",
            verdicts["P1_preservado"] == "SIM",
            verdicts["P2_preservado"] == "SIM",
            verdicts["P3_preservado"] == "SIM",
            verdicts["E3_preservado"] == "SIM",
            verdicts["E4_preservado"] == "SIM",
            verdicts["C_continua_corrigido"] == "SIM",
            verdicts["novos_falsos_positivos_relevantes"] == "NÃO",
        ]
    )
    verdicts["T5_pode_virar_config_oficial"] = "SIM" if can_official else "NÃO"

    # Comparison table rows
    compare_rows = []
    # scenarios
    for key in ("P1", "P2", "P3", "P4", "E1", "E2", "E3", "E4"):
        bl = phases.get("BASELINE", {}).get(key, {})
        t5 = phases.get("T5", {}).get(key, {})
        if not bl and not t5:
            continue
        bl_s = f"{bl.get('max_state')} near={bl.get('pct_near_or_better')}% inter={bl.get('pct_interaction')}% det={bl.get('pct_fresh_detection')}%"
        t5_s = f"{t5.get('max_state')} near={t5.get('pct_near_or_better')}% inter={t5.get('pct_interaction')}% det={t5.get('pct_fresh_detection')}%"
        regress = "NÃO"
        if key in ("P1", "P2", "P3", "E3") and t5.get("pct_interaction", 0) + 10 < bl.get(
            "pct_interaction", 0
        ):
            if t5.get("pct_near_or_better", 0) < 50:
                regress = "SIM"
        if key == "P4" and not p4_pass:
            regress = "SIM"
        if key == "E1" and t5.get("pct_interaction", 0) > 0:
            regress = "SIM"
        if key == "C" and not c_ok:
            regress = "SIM"
        compare_rows.append(
            {
                "scenario": key,
                "baseline": bl_s,
                "t5": t5_s,
                "change": f"{bl.get('max_state')}→{t5.get('max_state')}",
                "regression": regress,
            }
        )

    # full videos
    for vname, meta in videos.items():
        if vname not in runs:
            continue
        bl = runs[vname]["configs"]["BASELINE"]["summary"]
        t5 = runs[vname]["configs"]["T5"]["summary"]
        change = f"{bl['max_state']}→{t5['max_state']}"
        regress = "NÃO"
        if meta["role"] == "C" and t5["pct_interaction"] > 0:
            regress = "SIM"
        if not meta["has_phone"] and meta["role"] != "C":
            if t5["pct_near_or_better"] > bl["pct_near_or_better"] + 5 and t5["pct_near_or_better"] >= 10:
                # new phone states on no-phone
                if any(n["video"] == vname and not n["acceptable"] for n in neg_table):
                    regress = "SIM"
        compare_rows.append(
            {
                "scenario": vname,
                "baseline": f"{bl['max_state']} det={bl['pct_detection']}% inter={bl['pct_interaction']}%",
                "t5": f"{t5['max_state']} det={t5['pct_detection']}% inter={t5['pct_interaction']}%",
                "change": change,
                "regression": regress,
            }
        )

    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "official_config_unchanged": True,
        "configs": configs,
        "phases": phases,
        "videos": {
            v: {
                "meta": runs[v]["meta"],
                "BASELINE": {
                    "summary": runs[v]["configs"]["BASELINE"]["summary"],
                    "interaction_frames": runs[v]["configs"]["BASELINE"]["interaction_frames"],
                    "episodes": runs[v]["configs"]["BASELINE"]["episodes_non_not_detected"],
                },
                "T5": {
                    "summary": runs[v]["configs"]["T5"]["summary"],
                    "interaction_frames": runs[v]["configs"]["T5"]["interaction_frames"],
                    "episodes": runs[v]["configs"]["T5"]["episodes_non_not_detected"],
                },
            }
            for v in runs
        },
        "compare_rows": compare_rows,
        "negatives": neg_table,
        "verdicts": verdicts,
        "samples": {
            v: {
                "BASELINE": runs[v]["configs"]["BASELINE"]["samples_compact"],
                "T5": runs[v]["configs"]["T5"]["samples_compact"],
            }
            for v in runs
        },
    }

    json_path = OUTPUT_DIR / "T5_REGRESSION_BASELINE_VS_T5.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[done]", verdicts)
    print("wrote", json_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
