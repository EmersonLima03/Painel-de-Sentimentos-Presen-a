#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Experimento CONTROLADO P4: matriz threshold × ROI.
NÃO altera config oficial, app/ permanente, nem apaga evidências.
Só monkey-patch em memória + saída em experiments/.../output/.
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PRESENCA_ROOT = ROOT.parents[1]
INPUT_DIR = ROOT / "input"
OUTPUT_DIR = ROOT / "output"
OUT_DIR = OUTPUT_DIR / "p4_threshold_roi"


PHASES_P = [
    ("P1", 0.0, 11.5, "assoc", "phone_in_hand|possible_phone_interaction|probable_phone_interaction"),
    ("P2", 11.5, 21.0, "assoc", "phone_in_hand|possible_phone_interaction|probable_phone_interaction"),
    ("P3", 21.0, 23.0, "assoc", "phone_in_hand|possible_phone_interaction|probable_phone_interaction"),
    ("P4", 23.0, 40.0, "assoc", "phone_in_hand|possible_phone_interaction|probable_phone_interaction"),
    # P5 ausente no take — métricas informativas apenas (esperado: não inventar GT)
    ("P5_NA", 36.0, 44.1, "info_only", None),
]

PHASES_E = [
    ("E1", 0.0, 36.0, "idle", "not_detected|phone_visible"),  # mãos longe: NÃO in_hand
    ("E2", 36.0, 43.5, "near", "phone_near_person|possible_phone_interaction|phone_visible|not_detected"),
    ("E3", 43.5, 75.0, "assoc", "phone_in_hand|possible_phone_interaction|probable_phone_interaction"),
    ("E4", 75.0, 100.4, "chest", "phone_visible|phone_near_person|not_detected|possible_phone_interaction"),
]

ASSOC_OK = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}
IN_HANDISH = ASSOC_OK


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


# --- ROI formulas (documentadas) ---
def roi_torso_baseline(person: Tuple[float, float, float, float]) -> Tuple[int, int, int, int]:
    px, py, pw, ph = person
    return (
        int(px - pw * 0.08),
        int(py + ph * 0.10),
        max(16, int(pw * 1.16)),
        max(16, int(ph * 0.62)),
    )


def roi_upper_baseline(person: Tuple[float, float, float, float]) -> Tuple[int, int, int, int]:
    px, py, pw, ph = person
    return (
        int(px - pw * 0.06),
        int(py - ph * 0.04),
        max(16, int(pw * 1.12)),
        max(16, int(ph * 0.48)),
    )


def roi_torso_expanded_desk(person: Tuple[float, float, float, float]) -> Tuple[int, int, int, int]:
    """Expande torso para cobrir tampo/baixo (mão + celular no desk)."""
    px, py, pw, ph = person
    return (
        int(px - pw * 0.15),
        int(py + ph * 0.08),
        max(16, int(pw * 1.30)),
        max(16, int(ph * 1.05)),  # ultrapassa base da person bbox → tampo
    )


ROI_DOCS = {
    "baseline": {
        "torso": "x=px-0.08pw, y=py+0.10ph, w=1.16pw, h=0.62ph",
        "upper": "x=px-0.06pw, y=py-0.04ph, w=1.12pw, h=0.48ph",
        "note": "ROI de produto atual (phone_yolo._torso_roi / _upper_phone_roi)",
    },
    "expanded_desk": {
        "torso": "x=px-0.15pw, y=py+0.08ph, w=1.30pw, h=1.05ph",
        "upper": "inalterado (baseline)",
        "note": "Monkey-patch experimental de _torso_roi para incluir tampo; upper mantido",
    },
}


def _apply_roi_mode(phone_yolo_mod, mode: str, orig: Dict[str, Callable]) -> None:
    if mode == "baseline":
        phone_yolo_mod._torso_roi = orig["torso"]
        phone_yolo_mod._upper_phone_roi = orig["upper"]
    else:
        phone_yolo_mod._torso_roi = roi_torso_expanded_desk
        phone_yolo_mod._upper_phone_roi = orig["upper"]


def _phase_metrics(rows: List[Dict[str, Any]], phases) -> Dict[str, Any]:
    out = {}
    for pid, t0, t1, kind, expected in phases:
        sub = [r for r in rows if t0 <= float(r["t"]) < t1]
        n = len(sub)
        if n == 0:
            out[pid] = {"frames": 0}
            continue
        det = sum(1 for r in sub if int(r["detections_count"] or 0) > 0 or r["hold"])
        assoc = sum(1 for r in sub if r["phone_state"] in ASSOC_OK)
        in_hand = sum(1 for r in sub if r["phone_state"] == "phone_in_hand")
        possible = sum(1 for r in sub if r["phone_state"] == "possible_phone_interaction")
        not_det = sum(1 for r in sub if r["phone_state"] == "not_detected")
        confs = [float(r["det_conf"]) for r in sub if r["det_conf"] is not None]
        # estabilidade: maior run de detecção
        best = cur = 0
        for r in sub:
            if int(r["detections_count"] or 0) > 0 or r["hold"]:
                cur += 1
                best = max(best, cur)
            else:
                cur = 0
        states = Counter(r["phone_state"] for r in sub)
        # FP heurística por kind
        fp = 0
        fn = 0
        if kind == "assoc":
            fn = n - assoc
            fp = 0  # não há "ausência de celular" nestas fases
        elif kind == "idle":
            fp = sum(1 for r in sub if r["phone_state"] in IN_HANDISH)
            fn = 0
        elif kind == "near":
            # aceitar near/visible/possible; penalizar só se total miss extremo
            ok = sum(
                1
                for r in sub
                if r["phone_state"]
                in (
                    "phone_near_person",
                    "phone_visible",
                    "possible_phone_interaction",
                    "probable_phone_interaction",
                    "phone_in_hand",
                    "not_detected",
                )
            )
            fp = sum(1 for r in sub if r["phone_state"] == "phone_in_hand")  # precoce in_hand
            fn = 0
        elif kind == "chest":
            fp = sum(1 for r in sub if r["phone_state"] == "phone_in_hand")
            fn = 0
        else:
            fp = fn = 0
        out[pid] = {
            "kind": kind,
            "t_start": t0,
            "t_end": t1,
            "frames": n,
            "pct_detection": round(100.0 * det / n, 1),
            "pct_association": round(100.0 * assoc / n, 1),
            "pct_in_hand": round(100.0 * in_hand / n, 1),
            "pct_possible": round(100.0 * possible / n, 1),
            "pct_not_detected": round(100.0 * not_det / n, 1),
            "conf_mean": round(sum(confs) / len(confs), 4) if confs else None,
            "conf_min": round(min(confs), 4) if confs else None,
            "conf_max": round(max(confs), 4) if confs else None,
            "stability_max_run_frames": best,
            "stability_max_run_s": round(best * 0.5, 1),
            "state_counts": dict(states),
            "fp_frames": fp,
            "fn_frames": fn,
            "expected_hint": expected,
            "pass_detection_50": det / n >= 0.50 if kind == "assoc" else None,
            "pass_assoc_50": assoc / n >= 0.50 if kind == "assoc" else None,
        }
    return out


def run_video_config(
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
    object.__setattr__(settings, "phone_yolo_conf_threshold", float(conf))
    object.__setattr__(settings, "phone_yolo_torso_conf_threshold", float(conf))
    # garantir settings singleton
    s2 = get_settings()
    object.__setattr__(s2, "phone_yolo_conf_threshold", float(conf))
    object.__setattr__(s2, "phone_yolo_torso_conf_threshold", float(conf))

    reset_ear_stability_for_tests()
    _apply_roi_mode(phone_yolo_mod, roi_mode, orig_rois)

    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)

    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
    every = max(1, int(round(fps / sample_hz)))
    rows = []
    idx = 0
    t0w = time.time()
    print(f"  [{label}] conf={conf} roi={roi_mode} video={video.name}")

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        t = idx / fps
        if idx % every == 0:
            faces = _face_boxes(detector, frame)
            pb = _person_from_face(faces, frame.shape)
            person = PersonTrack(
                track_id="exp-person-1",
                camera_id="exp-offline",
                first_seen_at=datetime.now(timezone.utc),
                last_seen_at=datetime.now(timezone.utc),
                bounding_box=pb,
                tracking_confidence=0.9,
            )
            tracks = eng.process_camera(
                camera_id="exp-offline",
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
            sources = sorted({str(d.get("source") or "?") for d in dets})
            rows.append(
                {
                    "t": round(t, 3),
                    "frame_idx": idx,
                    "phone_state": phone.get("state"),
                    "phone_reasons": list((phone or {}).get("reasons") or []),
                    "detections_count": int(dbg.get("detections_count") or len(dets) or 0),
                    "hold": bool(dbg.get("detection_hold_active")),
                    "det_conf": (sum(confs) / len(confs)) if confs else None,
                    "det_conf_max": max(confs) if confs else None,
                    "sources": sources,
                    "person_bbox": [round(v, 1) for v in pb],
                }
            )
        idx += 1
    cap.release()
    wall = round(time.time() - t0w, 2)

    _apply_roi_mode(phone_yolo_mod, "baseline", orig_rois)

    return {
        "label": label,
        "conf": conf,
        "roi_mode": roi_mode,
        "video": video.name,
        "sample_hz": sample_hz,
        "wall_s": wall,
        "n_samples": len(rows),
        "settings_applied": {
            "phone_yolo_conf_threshold": conf,
            "phone_yolo_torso_conf_threshold": conf,
            "roi": ROI_DOCS[roi_mode],
            "official_config_unchanged": True,
        },
        "rows": rows,
    }


def score_config(p_metrics: Dict[str, Any], e_metrics: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Score: recuperar P4 sem degradar P1-P3; FP E1 baixo; P5 N/A."""
    def pct(m, k, key="pct_association"):
        return float((m.get(k) or {}).get(key) or 0)

    p4 = pct(p_metrics, "P4")
    p4_det = pct(p_metrics, "P4", "pct_detection")
    p1 = pct(p_metrics, "P1")
    p2 = pct(p_metrics, "P2")
    p3 = pct(p_metrics, "P3")
    # baseline-ish floors
    p1_ok = p1 >= 60
    p2_ok = p2 >= 60
    p3_ok = p3 >= 40  # curto
    p4_ok = p4 >= 50 and p4_det >= 40
    e1_fp = int((e_metrics or {}).get("E1", {}).get("fp_frames") or 0) if e_metrics else None
    e3 = pct(e_metrics, "E3") if e_metrics else None
    e1_ok = True if e1_fp is None else e1_fp <= 4  # ≤2s @2Hz
    e3_ok = True if e3 is None else e3 >= 50

    rank = 0.0
    rank += min(p4, 100) * 1.5
    rank += min(p4_det, 100) * 1.0
    rank += min(p1, 100) * 0.6
    rank += min(p2, 100) * 0.6
    rank += min(p3, 100) * 0.4
    if e3 is not None:
        rank += min(e3, 100) * 0.5
    if e1_fp is not None:
        rank -= e1_fp * 3.0
    # penalizar conf muito baixa implicitamente via FP se houver

    return {
        "p4_recovered": p4_ok,
        "p1_ok": p1_ok,
        "p2_ok": p2_ok,
        "p3_ok": p3_ok,
        "e1_ok": e1_ok,
        "e3_ok": e3_ok,
        "rank_score": round(rank, 2),
        "balanced": bool(p4_ok and p1_ok and p2_ok and p3_ok and e1_ok and e3_ok),
    }


def analyze_hold(rows: List[Dict[str, Any]], t0=23.0, t1=40.0) -> Dict[str, Any]:
    sub = [r for r in rows if t0 <= float(r["t"]) < t1]
    if not sub:
        return {}
    hold_only = sum(1 for r in sub if r["hold"] and int(r["detections_count"] or 0) == 0)
    fresh = sum(1 for r in sub if int(r["detections_count"] or 0) > 0 and not r["hold"])
    both = sum(1 for r in sub if int(r["detections_count"] or 0) > 0 and r["hold"])
    none = sum(1 for r in sub if int(r["detections_count"] or 0) == 0 and not r["hold"])
    return {
        "frames": len(sub),
        "fresh_detection": fresh,
        "hold_active_with_det": both,
        "hold_only_no_fresh": hold_only,
        "neither": none,
        "pct_fresh": round(100.0 * fresh / len(sub), 1),
        "pct_hold_only": round(100.0 * hold_only / len(sub), 1),
        "interpretation": (
            "hold_mascarando"
            if hold_only > fresh and fresh < len(sub) * 0.3
            else "hold_auxiliar"
            if hold_only > 0
            else "hold_irrelevante_ou_det_continua"
        ),
    }


def main() -> int:
    _ensure_path()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    import app.vision.phone_yolo as phone_yolo_mod

    orig_rois = {
        "torso": phone_yolo_mod._torso_roi,
        "upper": phone_yolo_mod._upper_phone_roi,
    }

    video_p = INPUT_DIR / "P1-P5.mp4"
    video_e = INPUT_DIR / "E_mesa_uso.mp4"
    assert video_p.is_file(), video_p

    matrix = [
        ("BASELINE", 0.42, "baseline"),
        ("T1", 0.30, "baseline"),
        ("T2", 0.25, "baseline"),
        ("T3", 0.20, "baseline"),
        ("T4", 0.15, "baseline"),
        ("T5", 0.30, "expanded_desk"),
        ("T6", 0.25, "expanded_desk"),
        ("T7", 0.20, "expanded_desk"),
        ("T8", 0.15, "expanded_desk"),
    ]

    results = []
    for name, conf, roi in matrix:
        run = run_video_config(
            video=video_p,
            conf=conf,
            roi_mode=roi,
            sample_hz=2.0,
            phone_yolo_mod=phone_yolo_mod,
            orig_rois=orig_rois,
            label=name,
        )
        p_met = _phase_metrics(run["rows"], PHASES_P)
        entry = {
            "id": name,
            "conf": conf,
            "roi": roi,
            "is_baseline": name == "BASELINE",
            "p_phases": p_met,
            "hold_p4": analyze_hold(run["rows"]),
            "wall_s": run["wall_s"],
            "settings_applied": run["settings_applied"],
            "n_samples": run["n_samples"],
            # guardar amostras compactas
            "samples_compact": [
                {
                    "t": r["t"],
                    "state": r["phone_state"],
                    "n": r["detections_count"],
                    "hold": r["hold"],
                    "c": r["det_conf"],
                    "src": r["sources"],
                }
                for r in run["rows"]
            ],
        }
        results.append(entry)
        print(
            f"    -> P4 assoc={p_met['P4']['pct_association']}% det={p_met['P4']['pct_detection']}% "
            f"P1={p_met['P1']['pct_association']}% P2={p_met['P2']['pct_association']}%"
        )

    # Pré-ranking só com P
    for e in results:
        e["score_p_only"] = score_config(e["p_phases"], None)

    # Top candidatos + baseline → regressão E
    ranked = sorted(results, key=lambda x: x["score_p_only"]["rank_score"], reverse=True)
    to_e = []
    seen = set()
    for e in [results[0]] + ranked:  # baseline first
        if e["id"] in seen:
            continue
        to_e.append(e)
        seen.add(e["id"])
        if len(to_e) >= 4:
            break

    e_runs = {}
    if video_e.is_file():
        for e in to_e:
            run = run_video_config(
                video=video_e,
                conf=e["conf"],
                roi_mode=e["roi"],
                sample_hz=1.0,  # E é longo
                phone_yolo_mod=phone_yolo_mod,
                orig_rois=orig_rois,
                label=f"E_{e['id']}",
            )
            e_met = _phase_metrics(run["rows"], PHASES_E)
            e_runs[e["id"]] = {
                "e_phases": e_met,
                "n_samples": run["n_samples"],
                "wall_s": run["wall_s"],
                "samples_compact": [
                    {
                        "t": r["t"],
                        "state": r["phone_state"],
                        "n": r["detections_count"],
                        "hold": r["hold"],
                        "c": r["det_conf"],
                    }
                    for r in run["rows"]
                ],
            }
            e["e_phases"] = e_met
            e["score"] = score_config(e["p_phases"], e_met)
            print(
                f"  [E {e['id']}] E1_fp={e_met['E1']['fp_frames']} "
                f"E3_assoc={e_met['E3']['pct_association']}%"
            )
    else:
        for e in results:
            e["score"] = e["score_p_only"]

    for e in results:
        if "score" not in e:
            e["score"] = e["score_p_only"]

    # Escolher melhor equilibrado
    balanced = [e for e in results if e["score"].get("balanced")]
    if balanced:
        best = max(balanced, key=lambda x: x["score"]["rank_score"])
    else:
        # preferir P4 recuperado sem matar P1/P2
        cand = [
            e
            for e in results
            if e["score"].get("p4_recovered")
            and e["score"].get("p1_ok")
            and e["score"].get("p2_ok")
        ]
        best = max(cand or results, key=lambda x: x["score"]["rank_score"])

    baseline = results[0]

    # Classificação A/B/C
    if best["score"].get("p4_recovered") and best["score"].get("p1_ok") and best["id"] != "BASELINE":
        if best["conf"] <= 0.15 and (best.get("e_phases") or {}).get("E1", {}).get("fp_frames", 0) > 6:
            decision = "B"
            decision_note = "0.15 recupera P4 mas FP alto — threshold/ROI insuficientes sem tradeoff aceitável"
        else:
            decision = "A"
            decision_note = "Combinação threshold+ROI recupera P4 com P1–P3 preservados"
    elif not any(e["score"].get("p4_recovered") for e in results):
        decision = "C"
        decision_note = "Nenhuma combinação razoável recupera P4 → evidência para modelo/detector diferente"
    else:
        decision = "B"
        decision_note = "Recupera P4 só com degradação / FP inaceitável"

    # Hold analysis on best
    hold_note = best.get("hold_p4") or {}

    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "official_config_unchanged": True,
        "video_p": str(video_p.resolve()),
        "video_e": str(video_e.resolve()) if video_e.is_file() else None,
        "roi_formulas": ROI_DOCS,
        "matrix": [
            {
                "id": e["id"],
                "conf": e["conf"],
                "roi": e["roi"],
                "is_baseline": e["is_baseline"],
                "is_best": e["id"] == best["id"],
                "p_phases": e["p_phases"],
                "e_phases": e.get("e_phases"),
                "hold_p4": e.get("hold_p4"),
                "score": e["score"],
                "settings_applied": e["settings_applied"],
            }
            for e in results
        ],
        "baseline_id": baseline["id"],
        "best_id": best["id"],
        "best": {
            "id": best["id"],
            "conf": best["conf"],
            "roi": best["roi"],
            "score": best["score"],
            "p4": best["p_phases"]["P4"],
            "p1": best["p_phases"]["P1"],
            "p2": best["p_phases"]["P2"],
            "p3": best["p_phases"]["P3"],
            "e1_fp": (best.get("e_phases") or {}).get("E1", {}).get("fp_frames"),
            "e3": (best.get("e_phases") or {}).get("E3"),
            "hold_p4": hold_note,
        },
        "decision": decision,
        "decision_note": decision_note,
        "hold_recommendation": {
            "current_seconds": 3.0,
            "change": False,
            "reason": (
                "Não alterar hold automaticamente. "
                f"Em P4 na melhor config: fresh={hold_note.get('pct_fresh')}% "
                f"hold_only={hold_note.get('pct_hold_only')}% "
                f"({hold_note.get('interpretation')})."
            ),
        },
        "p5_status": {
            "current_video_valid_gt": False,
            "awaiting": "P5_idle_pickup.mp4",
            "spec": [
                "idle mesa ≥8s mãos afastadas",
                "idle confirmado ≥3s",
                "aproximação 3–6s",
                "toque 2–4s",
                "pegar 2–4s",
                "in_hand ≥8s",
                "manutenção ≥5s",
            ],
        },
        "e_regression_ids": list(e_runs.keys()),
        "samples": {e["id"]: e["samples_compact"] for e in results},
        "e_samples": {k: v["samples_compact"] for k, v in e_runs.items()},
    }

    json_path = OUTPUT_DIR / "p4_threshold_roi_results.json"
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    # também cópia na pasta do experimento
    (OUT_DIR / "p4_threshold_roi_results.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[done] best={best['id']} decision={decision} -> {json_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
