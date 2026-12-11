#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Experimentos in-memory HEADDOWN continuity (sem alterar código oficial)."""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "headdown_pose_diag"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

CAMERA = "headdown-cand"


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
        ttl_seconds=float(getattr(settings, "person_tracking_ttl_seconds", 8.0) or 8.0),
        max_time_lost_seconds=float(getattr(settings, "person_tracking_max_time_lost_seconds", 8.0) or 8.0),
        weak_max_time_lost_seconds=float(
            getattr(settings, "person_tracking_weak_max_time_lost_seconds", 2.0) or 2.0
        ),
        minimum_detection_confidence=float(
            getattr(settings, "person_tracking_min_detection_confidence", 0.40) or 0.40
        ),
        minimum_reassociation_iou=float(
            getattr(settings, "person_tracking_min_reassociation_iou", 0.30) or 0.30
        ),
        maximum_center_distance_ratio=float(
            getattr(settings, "person_tracking_max_center_distance_ratio", 0.35) or 0.35
        ),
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


def summarize_hd(samples: List[dict], t0=8.0, t1=48.0) -> Dict[str, Any]:
    win = [s for s in samples if t0 <= s["t"] <= t1]
    head_seq = [(s["t"], s.get("head")) for s in samples]

    def is_hd(st):
        return st is not None and "head_down" in str(st)

    segs = []
    cur = None
    for t, st in head_seq:
        if is_hd(st):
            if cur is None:
                cur = {"start": t, "end": t}
            else:
                cur["end"] = t
        else:
            if cur is not None:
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
        "occ_win": Counter(s.get("occ") for s in win).most_common(4),
        "drow_win": Counter(s.get("drow") for s in win).most_common(4),
    }


def summarize_generic(samples: List[dict]) -> Dict[str, Any]:
    return {
        "persistent": sum(1 for s in samples if s.get("head") == "head_down_persistent"),
        "hd_any": sum(
            1 for s in samples if s.get("head") and "head_down" in str(s.get("head"))
        ),
        "drow_fp": sum(
            1
            for s in samples
            if "possible" in str(s.get("drow") or "") or "probable" in str(s.get("drow") or "")
        ),
        "heads": Counter(s.get("head") for s in samples).most_common(5),
        "occ": Counter(s.get("occ") for s in samples).most_common(4),
        "occ_pos": sum(
            1
            for s in samples
            if s.get("occ")
            in ("possible_face_occlusion_by_hand", "persistent_possible_face_occlusion")
        ),
    }


# ---- patches ----
_ORIG: Dict[str, Any] = {}


def save_orig():
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    if not _ORIG:
        _ORIG["estimate"] = bp.estimate_body_pose
        _ORIG["tick"] = at.RealtimeAnalyticsEngine._tick_head_down_duration
        _ORIG["pose_assign"] = None  # filled lazily


def restore():
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    save_orig()
    bp.estimate_body_pose = _ORIG["estimate"]
    at.RealtimeAnalyticsEngine._tick_head_down_duration = _ORIG["tick"]


def patch_partial_obs_continuity():
    """Não zerar em head_forward com quality parcial; hold trata partial como face_gone;
    hold atravessa suppressed_by_face_occlusion se havia geom look-down."""
    import app.pipeline.analytics_track as at

    restore()
    orig_tick = _ORIG["tick"]

    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
        reasons = list((cache.head_state or {}).get("reasons") or [])
        # Marcar eyes_unobservable para paths de hold quando parcial
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        # Não deixar suppressed_by_face_occlusion zerar se geom look-down
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            geom = any(str(r).startswith("nose_shoulder_ratio=") for r in reasons) or (
                "wrist_near_prefer_occlusion" in reasons
            ) or ("wrist_near_chest_keep_head_down" in reasons)
            if geom and cache.head_down_since is not None:
                # Remover flag de suppress só para o tick (hold pode atuar)
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
        return orig_tick(self, cache, now=now)

    # Também: monkeypatch o reset imediato em process — via wrapping estimate? Better wrap tick only
    # e patch o bloco face_visible reset: intercept by wrapping a method that runs after pose.
    # Minimal: wrap _tick and also override head_forward reset by restoring since if partial.
    def tick2(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs0 = str((cache.head_state or {}).get("state") or "")
        # Se acabou de zerar por forward com partial, reabilitar since a partir de last_tick
        saved_since = cache.head_down_since
        saved_last = cache.head_down_last_tick
        saved_accum = cache.head_down_accum_seconds
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if hs0 == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            geom = any(str(r).startswith("nose_shoulder_ratio=") for r in reasons) or (
                "wrist_near_prefer_occlusion" in reasons
            ) or ("wrist_near_chest_keep_head_down" in reasons) or (
                "head_down_hold_through_inconclusive" in reasons
            )
            if geom or (saved_since is not None and q == "partially_observable"):
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
        # Se head_forward e partial e since foi zerado no bloco anterior do process...
        # O reset acontece ANTES do tick. Recuperar: se partial + (forward|turned) + tinha last_tick recente
        if hs0 in ("head_forward", "head_turned") and q == "partially_observable":
            if cache.head_down_since is None and saved_last is not None:
                # não temos saved — o process já zerou. Usar: se last_tick ainda?
                pass
            if cache.head_down_since is None and cache.head_down_last_tick is None:
                # tentar reconstruir a partir de head_down_accum se existir
                pass
        return orig_tick(self, cache, now=now)

    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick2


def patch_no_reset_forward_partial_in_process():
    """Patch mais direto: sobrescreve o reset face_visible no fluxo via estimate wrapper
    que marca head_forward como pose_inconclusive com reason especial quando ratio perto,
    OU altera tick + monkeypatch attribute.

    Melhor: wrap RealtimeAnalyticsEngine.process_camera is heavy.
    Wrap estimate_body_pose: se resultado head_forward e face_bbox area/person > 0.55,
    reprocessa sem face. Também: se head_down_geom demote wrist, keep head_down.
    """
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    restore()
    orig_est = _ORIG["estimate"]
    orig_tick = _ORIG["tick"]

    def estimate(frame, person_bbox, **kwargs):
        face_bbox = kwargs.get("face_bbox")
        # Face exagerada vs person → tratar como missing (YuNet no topo da cabeça)
        if face_bbox is not None and person_bbox is not None:
            _, _, fw, fh = face_bbox[:4]
            _, _, pw, ph = person_bbox[:4]
            face_a = max(0.0, float(fw) * float(fh))
            person_a = max(1.0, float(pw) * float(ph))
            if face_a / person_a >= 0.55:
                kwargs = dict(kwargs)
                kwargs["face_bbox"] = None
                face_bbox = None
        pr = orig_est(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        # Se geom look-down foi demotado por wrist → manter head_down
        if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            now = kwargs.get("now")
            since = kwargs.get("head_down_since")
            dur = (now - since) if (now is not None and since) else 0.0
            pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
            pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
            pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                "wrist_near_chest_keep_head_down",
                "recover_look_down_despite_wrist",
            ]
            # Não inventar oclusão forte se estamos preferindo postura
            if isinstance(pr.face_occlusion, dict) and str(pr.face_occlusion.get("state")) != "none":
                # manter oclusão observacional? Para L/K precisamos oclusão.
                # Só limpa se face_bbox era None (rosto realmente missing) e look-down geom.
                # Aqui só mudamos head; oclusão fica — arbitration chest_keep evita suppress.
                pass
        return pr

    def tick(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        hs = str((cache.head_state or {}).get("state") or "")
        # Continuity: partial → face_gone
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        # Se process zerou since em head_forward com face_visible+partial, reabrir hold
        # usando: se last_tick existe ainda — process zera last_tick também.
        # Workaround: se hs forward/turned e partial e accum era >0... já zerado.
        # Fix: preservar since no próprio process via monkeypatch do método interno.
        return orig_tick(self, cache, now=now)

    # Monkeypatch o reset no process: wrap _apply after pose by patching a small helper.
    # Mais simples: patch o trecho via wrapping estimate e convertendo head_forward
    # em pose_inconclusive quando quality... estimate não tem quality.
    # Converter head_forward → manter como forward mas NÃO zerar: patch process_camera loop.
    # Implementação prática: após estimate, se head_forward, anexar reason e no tick
    # se partial + forward + reasons aligned_torso → treat as hold candidate by
    # setting head_down_since from a side channel.

    # Side channel: store last head_down geom time on engine
    def tick_hold(self, cache, *, now: float):
        q = str((cache.observation_quality or {}).get("status") or "")
        if q == "partially_observable" and cache.eyes_unobservable_since is None:
            cache.eyes_unobservable_since = now
        hs = str((cache.head_state or {}).get("state") or "")
        reasons = list((cache.head_state or {}).get("reasons") or [])
        # Reabrir since se foi zerado indevidamente: usar atributo auxiliar
        aux = getattr(cache, "_hd_aux_since", None)
        if hs in ("head_down_short", "head_down_persistent", "head_supported"):
            if cache.head_down_since is not None:
                cache._hd_aux_since = cache.head_down_since
            elif aux is not None:
                cache.head_down_since = aux
        elif hs in ("head_forward", "head_turned") and q == "partially_observable" and aux is not None:
            # Restaurar e deixar orig_tick fazer reject_forward_without_face
            if cache.head_down_since is None:
                cache.head_down_since = aux
            if cache.head_down_last_tick is None:
                cache.head_down_last_tick = now  # gap 0
        elif hs == "pose_inconclusive":
            if "suppressed_by_face_occlusion" in reasons and aux is not None:
                geomish = (
                    any(str(r).startswith("nose_shoulder") for r in reasons)
                    or "wrist_near_prefer_occlusion" in reasons
                    or "wrist_near_chest_keep_head_down" in reasons
                    or "recover_look_down" in str(reasons)
                    or "no_pose_landmarks" in reasons  # cuidado L/K
                )
                # no_pose + occlusion é comum em HEADDOWN E L/K — só hold se aux e partial
                if q == "partially_observable" and (
                    any(str(r).startswith("nose_shoulder") for r in reasons)
                    or "wrist_near" in str(reasons)
                    or "recover_look_down" in str(reasons)
                ):
                    cache.head_state = {
                        **dict(cache.head_state or {}),
                        "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                        + ["hold_despite_occlusion_geom"],
                    }
                    if cache.head_down_since is None:
                        cache.head_down_since = aux
                    if cache.head_down_last_tick is None:
                        cache.head_down_last_tick = now
                elif geomish and "no_pose_landmarks" not in reasons:
                    cache.head_state = {
                        **dict(cache.head_state or {}),
                        "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                        + ["hold_despite_occlusion_geom"],
                    }
                    if cache.head_down_since is None:
                        cache.head_down_since = aux
                    if cache.head_down_last_tick is None:
                        cache.head_down_last_tick = now
            if cache.head_down_since is not None:
                cache._hd_aux_since = cache.head_down_since
        out = orig_tick(self, cache, now=now)
        # Persistir aux após tick
        if cache.head_down_since is not None:
            cache._hd_aux_since = cache.head_down_since
        elif hs in ("head_forward", "head_turned") and q != "partially_observable":
            cache._hd_aux_since = None
        return out

    bp.estimate_body_pose = estimate
    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick_hold


def patch_geom_keep_wrist_only():
    """Só: head_down_geom + wrist → keep head_down (chest reason). + face oversized→missing."""
    import app.vision.body_pose as bp

    restore()
    orig_est = _ORIG["estimate"]

    def estimate(frame, person_bbox, **kwargs):
        face_bbox = kwargs.get("face_bbox")
        if face_bbox is not None and person_bbox is not None:
            _, _, fw, fh = face_bbox[:4]
            _, _, pw, ph = person_bbox[:4]
            if (float(fw) * float(fh)) / max(1.0, float(pw) * float(ph)) >= 0.55:
                kwargs = dict(kwargs)
                kwargs["face_bbox"] = None
        pr = orig_est(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        if "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            # Só recupera se havia evidência de look-down antes do demote —
            # o demote remove nose_shoulder do reasons? Looking at code: reasons.append wrist
            # AFTER setting head_down_geom True, so nose_shoulder is NOT appended when demoted!
            # Recover always on wrist demote is aggressive for L/K+lookdown.
            # Only recover when face_missing (kwargs face None) OR after oversized strip
            if kwargs.get("face_bbox") is None or face_bbox is None:
                now = kwargs.get("now")
                since = kwargs.get("head_down_since")
                dur = (now - since) if (now is not None and since) else 0.0
                pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                    "wrist_near_chest_keep_head_down",
                    "face_missing_keep_look_down",
                ]
        return pr

    bp.estimate_body_pose = estimate


def patch_partial_forward_hold_only():
    """Mínimo: partial quality → não zerar forward; hold; sem mexer oclusão."""
    import app.pipeline.analytics_track as at

    restore()
    orig_tick = _ORIG["tick"]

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
        out = orig_tick(self, cache, now=now)
        if cache.head_down_since is not None:
            cache._hd_aux_since = cache.head_down_since
        elif q != "partially_observable":
            if hs not in ("pose_inconclusive",):
                cache._hd_aux_since = None
        return out

    at.RealtimeAnalyticsEngine._tick_head_down_duration = tick


def patch_combo_best():
    """oversized face missing + wrist keep when face missing + partial forward hold +
    hold through occlusion only with wrist/geom reasons (não no_pose puro)."""
    patch_no_reset_forward_partial_in_process()


def patch_nose_hysteresis_and_partial():
    """
    Hysteresis: se já em head_down_since e nose_to_shoulder > 0, manter geom.
    + não demotar wrist quando geom (usar chest_keep).
    + partial forward hold.
    Sem oversized face (testar se hysteresis sozinha basta).
    """
    import app.vision.body_pose as bp
    import app.pipeline.analytics_track as at

    restore()
    orig_est = _ORIG["estimate"]
    orig_tick = _ORIG["tick"]

    def estimate(frame, person_bbox, **kwargs):
        # face oversized → missing (YuNet no crown)
        face_bbox = kwargs.get("face_bbox")
        if face_bbox is not None and person_bbox is not None:
            _, _, fw, fh = face_bbox[:4]
            _, _, pw, ph = person_bbox[:4]
            if (float(fw) * float(fh)) / max(1.0, float(pw) * float(ph)) >= 0.55:
                kwargs = dict(kwargs)
                kwargs["face_bbox"] = None
        pr = orig_est(frame, person_bbox, **kwargs)
        reasons = list(pr.reasons or [])
        since = kwargs.get("head_down_since")
        now = kwargs.get("now")
        # Pós: se forward/inconclusive mas temos landmarks e since ativo, reavaliar ratio
        lms = pr.landmarks or {}
        nose = lms.get("nose")
        ls = lms.get("left_shoulder")
        rs = lms.get("right_shoulder")
        if since is not None and nose and ls and rs and pr.head_state in (
            "head_forward",
            "pose_inconclusive",
            "head_turned",
        ):
            shoulder_cy = (float(ls["y"]) + float(rs["y"])) / 2.0
            shoulder_w = max(1.0, abs(float(rs["x"]) - float(ls["x"])))
            nts = (float(nose["y"]) - shoulder_cy) / shoulder_w
            # Continuity: nariz ainda abaixo/linha dos ombros (look-down fraco)
            if nts > 0.0 and "wrist_near_prefer_occlusion" not in reasons:
                dur = (now - since) if now is not None else 0.0
                pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                pr.reasons = reasons + [f"nose_hysteresis_ratio={nts:.2f}"]
            elif nts > 0.0 and "wrist_near_prefer_occlusion" in reasons:
                # Prefer posture over false occlusion while hysteresis active
                dur = (now - since) if now is not None else 0.0
                pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                    "wrist_near_chest_keep_head_down",
                    f"nose_hysteresis_ratio={nts:.2f}",
                ]
        elif "wrist_near_prefer_occlusion" in reasons and pr.head_state == "pose_inconclusive":
            if kwargs.get("face_bbox") is None:
                dur = (now - since) if (now is not None and since) else 0.0
                pr.head_state = "head_down_persistent" if dur >= 8.0 else "head_down_short"
                pr.head_confidence = max(float(pr.head_confidence or 0), 0.55)
                pr.reasons = [r for r in reasons if r != "wrist_near_prefer_occlusion"] + [
                    "wrist_near_chest_keep_head_down",
                    "face_missing_keep_look_down",
                ]
        return pr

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
        # hold through occlusion suppress if hysteresis reason present
        reasons = list((cache.head_state or {}).get("reasons") or [])
        if hs == "pose_inconclusive" and "suppressed_by_face_occlusion" in reasons:
            if any("hysteresis" in str(r) or "chest_keep" in str(r) or "nose_shoulder" in str(r) for r in reasons):
                cache.head_state = {
                    **dict(cache.head_state or {}),
                    "reasons": [r for r in reasons if r != "suppressed_by_face_occlusion"]
                    + ["hold_despite_occlusion_geom"],
                }
                if cache.head_down_since is None and aux is not None:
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
    ("partial_forward_hold", patch_partial_forward_hold_only),
    ("geom_keep_wrist_face_missing", patch_geom_keep_wrist_only),
    ("combo_oversized_wrist_partial", patch_combo_best),
    ("nose_hysteresis_partial", patch_nose_hysteresis_and_partial),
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

    # Fase 1: só HEADDOWN em todos os candidatos
    matrix: Dict[str, Any] = {}
    for cname, installer in CANDIDATES:
        print(f"\n===== {cname} / HEADDOWN =====", flush=True)
        installer()
        samples = run_pipeline(videos["HEADDOWN"], 2.0)
        m = summarize_hd(samples)
        matrix[cname] = {"HEADDOWN": m}
        print(json.dumps(m, ensure_ascii=False), flush=True)
        (OUT / f"{cname}_headdown_samples.json").write_text(
            json.dumps(samples, ensure_ascii=False), encoding="utf-8"
        )

    # Fase 2: regressão F/I/L/K nos candidatos que melhoram HD
    def score(m):
        return (m.get("persistent", 0), m.get("max_seg", 0), m.get("hd_any", 0))

    ranked = sorted(
        ((c, matrix[c]["HEADDOWN"]) for c in matrix),
        key=lambda x: score(x[1]),
        reverse=True,
    )
    print("\nRANKED", [(c, score(m)) for c, m in ranked], flush=True)

    # Sempre regredir baseline + top 2 não-baseline
    to_reg = ["baseline"]
    for c, _ in ranked:
        if c != "baseline" and c not in to_reg:
            to_reg.append(c)
        if len(to_reg) >= 3:
            break

    for cname in to_reg:
        installer = dict(CANDIDATES)[cname]
        for vname in ("F", "I", "L", "K"):
            print(f"\n===== {cname} / {vname} =====", flush=True)
            installer()
            samples = run_pipeline(videos[vname], 2.0)
            m = summarize_generic(samples)
            matrix[cname][vname] = m
            print(json.dumps(m, ensure_ascii=False), flush=True)

    (OUT / "CANDIDATE_MATRIX.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("WROTE", OUT / "CANDIDATE_MATRIX.json", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
