#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Candidato final: continuity-only face_missing + wrist keep + partial hold."""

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
CAMERA = "headdown-final"
_ORIG: Dict[str, Any] = {}


def _faces(det, frame):
    try:
        return [
            (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
            for d in det.detect_detailed(frame)
        ]
    except Exception:
        return []


def run_pipeline(video: Path) -> List[dict]:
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
        model_path="yolov8n.pt",
        ttl_seconds=8.0,
        max_time_lost_seconds=8.0,
        weak_max_time_lost_seconds=2.0,
        minimum_detection_confidence=0.40,
        minimum_reassociation_iou=0.30,
        maximum_center_distance_ratio=0.35,
    )
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / 2.0)))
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
                now=t,
            )
            tr = tracks[0] if tracks else {}
            if len(tracks) > 1:
                tr = max(
                    tracks,
                    key=lambda tt: float((tt.get("person_bbox") or [0, 0, 0, 0])[2])
                    * float((tt.get("person_bbox") or [0, 0, 0, 0])[3]),
                )
            hs = tr.get("head_state") or {}
            dr = tr.get("drowsiness") or {}
            occ = tr.get("face_occlusion") or {}
            samples.append(
                {
                    "t": round(t, 3),
                    "head": hs.get("state") if isinstance(hs, dict) else hs,
                    "drow": dr.get("state") if isinstance(dr, dict) else dr,
                    "occ": occ.get("state") if isinstance(occ, dict) else occ,
                    "q": (tr.get("observation_quality") or {}).get("status"),
                }
            )
        idx += 1
    cap.release()
    return samples


def summarize_hd(samples, t0=8.0, t1=48.0):
    win = [s for s in samples if t0 <= s["t"] <= t1]
    seq = [(s["t"], s.get("head")) for s in samples]

    def is_hd(st):
        return st is not None and "head_down" in str(st)

    segs, cur = [], None
    for t, st in seq:
        if is_hd(st):
            cur = {"start": t, "end": t} if cur is None else {**cur, "end": t}
        elif cur is not None:
            cur["dur"] = round(cur["end"] - cur["start"], 3)
            segs.append(cur)
            cur = None
    if cur:
        cur["dur"] = round(cur["end"] - cur["start"], 3)
        segs.append(cur)
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(1 for s in samples if is_hd(s.get("head"))),
        "max_seg": max((x["dur"] for x in segs), default=0.0),
        "n_segs": len(segs),
        "first_persist": next((t for t, st in seq if st == "head_down_persistent"), None),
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
        "segs": segs[:8],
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


def patch_continuity_pack():
    """
    1) Se já em head_down_since e quality seria parcial — estimate não vê quality;
       proxy: se head_down_since set, passar face_bbox=None (continuidade corporal).
    2) wrist demote → keep head_down + chest_keep.
    3) tick: partial → face_gone; restore since on forward; hold through occlusion if geom.
    """
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    restore()
    orig = _ORIG["estimate"]
    orig_tick = _ORIG["tick"]

    def estimate(frame, person_bbox, **kwargs):
        since = kwargs.get("head_down_since")
        # Continuidade: após evidência válida, não confiar em face YuNet espúria no crown
        if since is not None and kwargs.get("face_bbox") is not None:
            kwargs = dict(kwargs)
            kwargs["face_bbox"] = None
        pr = orig(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        now = kwargs.get("now")
        if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            dur = (now - since) if (now is not None and since) else 0.0
            pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
            pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
            pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                "wrist_near_chest_keep_head_down",
                "prefer_look_down_over_wrist_occlusion",
            ]
        # hysteresis continue
        since = kwargs.get("head_down_since")
        if since is not None and pr.head_state in ("head_forward", "pose_inconclusive", "head_turned"):
            lms = pr.landmarks or {}
            nose, ls, rs = lms.get("nose"), lms.get("left_shoulder"), lms.get("right_shoulder")
            if nose and ls and rs:
                shoulder_cy = (float(ls["y"]) + float(rs["y"])) / 2.0
                shoulder_w = max(1.0, abs(float(rs["x"]) - float(ls["x"])))
                nts = (float(nose["y"]) - shoulder_cy) / shoulder_w
                if nts > 0.0 or float(nose.get("v") or 0) < 0.40:
                    # nose fraco / abaixo linha → manter
                    if nts > -0.05:  # allow slightly above for crown jitter
                        dur = (now - since) if now is not None else 0.0
                        pr.head_state = (
                            "head_down_persistent" if dur >= 8.0 else "head_down_short"
                        )
                        pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                        pr.reasons = list(pr.reasons or []) + [
                            f"nose_hysteresis_ratio={nts:.2f}"
                        ]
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
                or "face_missing" in str(r)
                or "shoulders_without_face" in str(r)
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


def patch_partial_plus_face_strip_always_when_partial():
    """Contraste: strip face sempre que partial (pode quebrar L/K/I)."""
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    restore()
    # Wrap process by wrapping estimate called from engine — need quality on cache.
    # Use thread-local / monkeypatch of estimate_body_pose via a wrapper installed
    # on RealtimeAnalyticsEngine that sets a global quality flag — too heavy.
    # Instead: patch estimate to accept and we patch the call site in analytics.
    orig_est = _ORIG["estimate"]
    orig_tick = _ORIG["tick"]
    import app.pipeline.analytics_track as at_mod

    # Monkeypatch estimate_body_pose import used inside process: replace module function
    # and also wrap RealtimeAnalyticsEngine to set face None based on cache quality.
    # Simplest reliable way: wrap _tick is not enough. Patch estimate_body_pose at call
    # by replacing the method process uses — patch `at_mod` local import path.

    def estimate(frame, person_bbox, **kwargs):
        # Caller must set kwargs['_force_face_missing']
        if kwargs.pop("_force_face_missing", False):
            kwargs = dict(kwargs)
            kwargs["face_bbox"] = None
        return orig_est(frame, person_bbox, **kwargs)

    # Patch the actual call inside process_camera by wrapping a private helper if any.
    # Fallback: wrap estimate and use a mutable flag set from tick — racey.
    # Better: monkeypatch RealtimeAnalyticsEngine.process_camera is huge.
    # Use: wrap estimate_body_pose AND patch analytics_track.estimate by replacing
    # the function object before each process, reading quality from... can't.

    # Implement by patching analytics_track.RealtimeAnalyticsEngine after class load:
    eng_cls = at_mod.RealtimeAnalyticsEngine
    if not hasattr(eng_cls, "_hd_orig_process"):
        eng_cls._hd_orig_process = eng_cls.process_camera

    def process_camera(self, *args, **kwargs):
        # Intercept by temporarily wrapping estimate based on per-track quality
        # inside a custom estimate that reads from self — set attribute.
        def est(frame, person_bbox, **kw):
            # Prefer force missing when any track cache is partial — approximate:
            # use kw head_down_since OR check self._tracks caches for partial
            force = False
            for c in getattr(self, "_caches", {}).values() if hasattr(self, "_caches") else []:
                pass
            # Walk known caches
            caches = []
            for attr in ("_track_caches", "tracks", "_caches", "_by_key"):
                obj = getattr(self, attr, None)
                if isinstance(obj, dict):
                    caches = list(obj.values())
                    break
            for c in caches:
                q = str((getattr(c, "observation_quality", None) or {}).get("status") or "")
                if q == "partially_observable":
                    force = True
                    break
            if force:
                kw = dict(kw)
                kw["face_bbox"] = None
            pr = orig_est(frame, person_bbox, **kw)
            reasons = list(pr.reasons or [])
            now, since = kw.get("now"), kw.get("head_down_since")
            if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
                dur = (now - since) if (now is not None and since) else 0.0
                pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                    "wrist_near_chest_keep_head_down",
                    "prefer_look_down_over_wrist_occlusion",
                ]
            return pr

        bp.estimate_body_pose = est
        try:
            return eng_cls._hd_orig_process(self, *args, **kwargs)
        finally:
            bp.estimate_body_pose = estimate  # keep patched entry

    # Also tick partial
    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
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
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            keep = any(
                "chest_keep" in str(r)
                or "face_missing" in str(r)
                or "shoulders_without_face" in str(r)
                or str(r).startswith("nose_shoulder")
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

    eng_cls.process_camera = process_camera
    at_mod.RealtimeAnalyticsEngine._tick_head_down_duration = tick
    bp.estimate_body_pose = estimate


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
    # Only continuity pack (safe by design)
    restore()
    patch_continuity_pack()
    matrix = {"continuity_pack": {}}
    for vname, vpath in videos.items():
        print(f"\n===== continuity_pack / {vname} =====", flush=True)
        samples = run_pipeline(vpath)
        m = summarize_hd(samples) if vname == "HEADDOWN" else summarize_g(samples)
        matrix["continuity_pack"][vname] = m
        print(json.dumps(m, ensure_ascii=False), flush=True)
        if vname == "HEADDOWN":
            (OUT / "continuity_pack_headdown.json").write_text(
                json.dumps(samples, ensure_ascii=False), encoding="utf-8"
            )
    (OUT / "FINAL_CANDIDATE.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
