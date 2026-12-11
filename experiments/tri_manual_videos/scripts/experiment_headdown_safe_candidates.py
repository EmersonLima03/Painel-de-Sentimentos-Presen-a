#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Candidatos seguros HEADDOWN — sem oversized-face (quebra F)."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "headdown_pose_diag"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"
CAMERA = "headdown-safe"

_ORIG: Dict[str, Any] = {}


def _faces(det, frame):
    try:
        return [
            (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
            for d in det.detect_detailed(frame)
        ]
    except Exception:
        return []


def run_pipeline(video: Path, sample_hz: float = 2.0) -> List[dict]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.person_tracker import create_person_tracker

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    tracker = create_person_tracker(
        camera_id=CAMERA,
        prefer_bytetrack=True,
        model_path=str(getattr(settings, "person_tracking_model_path", None) or "yolov8n.pt"),
        ttl_seconds=8.0,
        max_time_lost_seconds=8.0,
        weak_max_time_lost_seconds=2.0,
        minimum_detection_confidence=0.40,
        minimum_reassociation_iou=0.30,
        maximum_center_distance_ratio=0.35,
        tracker_yaml=getattr(settings, "person_tracking_bytetrack_yaml", None),
    )
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / sample_hz)))
    samples = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
            pts = tracker.update([], frame, t)
            faces = _faces(detector, frame)
            tracks = eng.process_camera(
                camera_id=CAMERA,
                frame=frame,
                matches=[{"confidence": 0.5} for _ in faces],
                boxes=faces,
                person_tracks=pts or None,
                person_tracker_debug=dict(getattr(tracker, "last_debug", {}) or {}),
                now=t,
            )
            tr = tracks[0] if tracks else {}
            if len(tracks) > 1:

                def area(tt):
                    bb = tt.get("person_bbox") or tt.get("bbox") or [0, 0, 0, 0]
                    return float(bb[2]) * float(bb[3]) if len(bb) >= 4 else 0

                tr = max(tracks, key=area)
            hs = tr.get("head_state") or {}
            dr = tr.get("drowsiness") or {}
            occ = tr.get("face_occlusion") or {}
            q = tr.get("observation_quality") or {}
            samples.append(
                {
                    "t": round(t, 3),
                    "head": hs.get("state") if isinstance(hs, dict) else hs,
                    "head_reasons": list((hs or {}).get("reasons") or [])[:6]
                    if isinstance(hs, dict)
                    else [],
                    "drow": dr.get("state") if isinstance(dr, dict) else dr,
                    "occ": occ.get("state") if isinstance(occ, dict) else occ,
                    "quality": q.get("status") if isinstance(q, dict) else q,
                }
            )
        idx += 1
    cap.release()
    return samples


def summarize_hd(samples, t0=8.0, t1=48.0):
    win = [s for s in samples if t0 <= s["t"] <= t1]
    head_seq = [(s["t"], s.get("head")) for s in samples]

    def is_hd(st):
        return st is not None and "head_down" in str(st)

    segs, cur = [], None
    for t, st in head_seq:
        if is_hd(st):
            cur = {"start": t, "end": t} if cur is None else {**cur, "end": t}
        elif cur is not None:
            cur["dur"] = round(cur["end"] - cur["start"], 3)
            segs.append(cur)
            cur = None
    if cur is not None:
        cur["dur"] = round(cur["end"] - cur["start"], 3)
        segs.append(cur)
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(1 for s in samples if is_hd(s.get("head"))),
        "max_seg": max((x["dur"] for x in segs), default=0.0),
        "n_segs": len(segs),
        "first_persist": next((t for t, st in head_seq if st == "head_down_persistent"), None),
        "drow_fp": sum(
            1
            for s in win
            if "possible" in str(s.get("drow") or "") or "probable" in str(s.get("drow") or "")
        ),
        "heads_win": Counter(s.get("head") for s in win).most_common(5),
        "occ_pos_win": sum(
            1
            for s in win
            if s.get("occ")
            in ("possible_face_occlusion_by_hand", "persistent_possible_face_occlusion")
        ),
    }


def summarize_g(samples):
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(1 for s in samples if s.get("head") and "head_down" in str(s.get("head"))),
        "drow_fp": sum(
            1
            for s in samples
            if "possible" in str(s.get("drow") or "") or "probable" in str(s.get("drow") or "")
        ),
        "heads": Counter(s.get("head") for s in samples).most_common(5),
        "occ_pos": sum(
            1
            for s in samples
            if s.get("occ")
            in ("possible_face_occlusion_by_hand", "persistent_possible_face_occlusion")
        ),
        "quality": Counter(s.get("quality") for s in samples).most_common(3),
    }


def save_orig():
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    if not _ORIG:
        _ORIG["estimate"] = bp.estimate_body_pose
        _ORIG["tick"] = at.RealtimeAnalyticsEngine._tick_head_down_duration


def restore():
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    save_orig()
    bp.estimate_body_pose = _ORIG["estimate"]
    at.RealtimeAnalyticsEngine._tick_head_down_duration = _ORIG["tick"]


def patch_wrist_keep_on_geom():
    """Se head_down_geom foi demotado por wrist → manter head_down + chest_keep."""
    import app.vision.body_pose as bp

    restore()
    orig = _ORIG["estimate"]

    def estimate(frame, person_bbox, **kwargs):
        pr = orig(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            now, since = kwargs.get("now"), kwargs.get("head_down_since")
            dur = (now - since) if (now is not None and since) else 0.0
            pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
            pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
            pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                "wrist_near_chest_keep_head_down",
                "prefer_look_down_over_wrist_occlusion",
            ]
        return pr

    bp.estimate_body_pose = estimate


def patch_partial_continuity():
    """partial quality: face_gone para hold; restaurar since em forward; hold se geom/wrist."""
    import app.pipeline.analytics_track as at

    restore()
    orig_tick = _ORIG["tick"]

    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        aux = getattr(cache, "_hd_aux_since", None)
        if hs in ("head_down_short", "head_down_persistent", "head_supported"):
            if cache.head_down_since is not None:
                cache._hd_aux_since = cache.head_down_since
        elif hs in ("head_forward", "head_turned") and q == "partially_observable" and aux is not None:
            if cache.head_down_since is None:
                cache.head_down_since = aux
            if cache.head_down_last_tick is None:
                cache.head_down_last_tick = now
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            keep = any(
                str(r).startswith("nose_shoulder")
                or "chest_keep" in str(r)
                or "prefer_look_down" in str(r)
                or "wrist_near_prefer_occlusion" in str(r)
                for r in reasons
            )
            if keep and aux is not None and q == "partially_observable":
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
                if cache.head_down_since is None:
                    cache.head_down_since = aux
                if cache.head_down_last_tick is None:
                    cache.head_down_last_tick = now
        out = orig_tick(self, cache, now=now)
        if cache.head_down_since is not None:
            cache._hd_aux_since = cache.head_down_since
        return out

    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick


def patch_wrist_plus_partial():
    patch_wrist_keep_on_geom()
    # layer partial on top — need to compose
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    est = bp.estimate_body_pose
    # re-apply partial tick without restore
    orig_tick = _ORIG["tick"]

    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        aux = getattr(cache, "_hd_aux_since", None)
        if hs in ("head_down_short", "head_down_persistent", "head_supported"):
            if cache.head_down_since is not None:
                cache._hd_aux_since = cache.head_down_since
        elif hs in ("head_forward", "head_turned") and q == "partially_observable" and aux is not None:
            if cache.head_down_since is None:
                cache.head_down_since = aux
            if cache.head_down_last_tick is None:
                cache.head_down_last_tick = now
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            keep = any(
                str(r).startswith("nose_shoulder")
                or "chest_keep" in str(r)
                or "prefer_look_down" in str(r)
                or "wrist_near_prefer_occlusion" in str(r)
                for r in reasons
            )
            if keep and aux is not None and q == "partially_observable":
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
                if cache.head_down_since is None:
                    cache.head_down_since = aux
                if cache.head_down_last_tick is None:
                    cache.head_down_last_tick = now
        out = orig_tick(self, cache, now=now)
        if cache.head_down_since is not None:
            cache._hd_aux_since = cache.head_down_since
        return out

    bp.estimate_body_pose = est
    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick


def patch_hysteresis_only_if_partial_quality():
    """
    Hysteresis nose_to_shoulder>0 só se observation... estimate não tem quality.
    Proxy: só se face_bbox is None OR head_down_since já ativo (não inicia em F).
    + wrist keep on demote.
    + partial tick continuity.
    """
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    restore()
    orig = _ORIG["estimate"]
    orig_tick = _ORIG["tick"]

    def estimate(frame, person_bbox, **kwargs):
        pr = orig(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        since = kwargs.get("head_down_since")
        now = kwargs.get("now")
        # wrist demote → keep (só quando já havia geom = reason wrist_near_prefer)
        if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            dur = (now - since) if (now is not None and since) else 0.0
            pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
            pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
            pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                "wrist_near_chest_keep_head_down",
                "prefer_look_down_over_wrist_occlusion",
            ]
            reasons = list(pr.reasons)
        # hysteresis: só CONTINUA se since já existe (não inicia FP em F)
        if since is not None and pr.head_state in ("head_forward", "pose_inconclusive", "head_turned"):
            lms = pr.landmarks or {}
            nose, ls, rs = lms.get("nose"), lms.get("left_shoulder"), lms.get("right_shoulder")
            if nose and ls and rs:
                shoulder_cy = (float(ls["y"]) + float(rs["y"])) / 2.0
                shoulder_w = max(1.0, abs(float(rs["x"]) - float(ls["x"])))
                nts = (float(nose["y"]) - shoulder_cy) / shoulder_w
                if nts > 0.0:
                    dur = (now - since) if now is not None else 0.0
                    pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                    pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                    pr.reasons = list(pr.reasons or []) + [f"nose_hysteresis_ratio={nts:.2f}"]
        return pr

    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        aux = getattr(cache, "_hd_aux_since", None)
        if hs in ("head_down_short", "head_down_persistent", "head_supported"):
            if cache.head_down_since is not None:
                cache._hd_aux_since = cache.head_down_since
        elif hs in ("head_forward", "head_turned") and q == "partially_observable" and aux is not None:
            if cache.head_down_since is None:
                cache.head_down_since = aux
            if cache.head_down_last_tick is None:
                cache.head_down_last_tick = now
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            keep = any(
                "chest_keep" in str(r)
                or "hysteresis" in str(r)
                or str(r).startswith("nose_shoulder")
                or "prefer_look_down" in str(r)
                for r in reasons
            )
            if keep and aux is not None:
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
                if cache.head_down_since is None:
                    cache.head_down_since = aux
                if cache.head_down_last_tick is None:
                    cache.head_down_last_tick = now
        out = orig_tick(self, cache, now=now)
        if cache.head_down_since is not None:
            cache._hd_aux_since = cache.head_down_since
        return out

    bp.estimate_body_pose = estimate
    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick


CANDIDATES = [
    ("baseline", restore),
    ("wrist_keep_on_geom", patch_wrist_keep_on_geom),
    ("partial_continuity", patch_partial_continuity),
    ("wrist_plus_partial", patch_wrist_plus_partial),
    ("hysteresis_continue_only", patch_hysteresis_only_if_partial_quality),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    save_orig()
    videos = {
        "HEADDOWN": INPUT / "HEADDOWN_rosto_invisivel_corpo_presente.mp4",
        "F": INPUT / "F_digitando.mp4",
        "I": INPUT / "Iperfil.mp4",
        "L": INPUT / "L_uma_mao_cobrindo_rosto.mp4",
        "K": INPUT / "K_duas_maos_cobrindo_rosto.mp4",
    }
    matrix = {}
    # All candidates on all videos (smaller set of safer ones)
    for cname, installer in CANDIDATES:
        matrix[cname] = {}
        for vname, vpath in videos.items():
            print(f"\n===== {cname} / {vname} =====", flush=True)
            installer()
            samples = run_pipeline(vpath, 2.0)
            m = summarize_hd(samples) if vname == "HEADDOWN" else summarize_g(samples)
            matrix[cname][vname] = m
            print(json.dumps(m, ensure_ascii=False), flush=True)
    (OUT / "SAFE_CANDIDATE_MATRIX.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("WROTE", OUT / "SAFE_CANDIDATE_MATRIX.json", flush=True)


if __name__ == "__main__":
    main()
