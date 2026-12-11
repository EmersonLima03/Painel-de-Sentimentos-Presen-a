#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Candidatos fortes v2 — só C_rep2 / P1-P5 / E_mesa (rápido)."""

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
OUT = ROOT / "output" / "c_rep2_diag"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

PROMO = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}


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


def _iou(a, b) -> float:
    ax, ay, aw, ah = a[:4]
    bx, by, bw, bh = b[:4]
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    if inter <= 0:
        return 0.0
    return inter / max(1.0, aw * ah + bw * bh - inter)


def _headset_geom(pp, phone, face) -> bool:
    if face is None:
        return False
    x, y, w, h = phone[:4]
    hw = float(h) / max(float(w), 1.0)
    if hw < 2.15:
        return False
    if not pp._phone_lateral_to_face(phone, face):
        return False
    fcy = face[1] + face[3] / 2.0
    pcy = y + h / 2.0
    dy = abs(pcy - fcy) / max(float(face[3]), 1.0)
    return dy < 0.08


def install(name: str) -> None:
    import app.vision.phone_yolo as py
    import app.vision.person_phone as pp

    if not hasattr(install, "_orig"):
        install._orig = {
            "filter": py._filter_phones_with_person_context,
            "plausible": py._bbox_plausible,
            "assoc_update": pp.PersonPhoneAssociator.update,
            "heuristic": pp._phone_in_hand_heuristic,
        }

    o = install._orig
    py._bbox_plausible = o["plausible"]
    py._filter_phones_with_person_context = o["filter"]
    pp.PersonPhoneAssociator.update = o["assoc_update"]
    pp._phone_in_hand_heuristic = o["heuristic"]

    if name == "baseline":
        return

    if name == "drop_hw_ge_2.15_always":
        def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
            kept = o["filter"](phones, dets_debug, rejected, person_boxes, wrists=wrists)
            out, dbg = [], []
            for i, ph in enumerate(kept):
                hw = ph[3] / max(float(ph[2]), 1.0)
                if hw >= 2.15:
                    rej = dict(dets_debug[i] if i < len(dets_debug) else {"bbox": list(ph[:4])})
                    rej["reject_reason"] = "aspect_tall_borderline_phone"
                    rejected.append(rej)
                    continue
                out.append(ph)
                if i < len(dets_debug):
                    dbg.append(dets_debug[i])
            dets_debug[:] = dbg
            return out
        py._filter_phones_with_person_context = filt
        return

    if name == "assoc_block_all_inhand_headset":
        # bloqueia wrist + heuristic + limpa hold se só headset
        orig_update = o["assoc_update"]
        orig_near = pp._near_wrist
        orig_heu = o["heuristic"]

        def update(self, *args, **kwargs):
            face_bboxes = kwargs.get("face_bboxes") or {}

            def near_guard(phone, wrist, person):
                if not orig_near(phone, wrist, person):
                    return False
                for face in face_bboxes.values():
                    if _headset_geom(pp, phone, face):
                        return False
                return True

            def heu_guard(phone, person, face=None):
                if face is not None and _headset_geom(pp, phone, face):
                    return False
                for f in face_bboxes.values():
                    if _headset_geom(pp, phone, f):
                        return False
                return orig_heu(phone, person, face)

            pp._near_wrist = near_guard
            pp._phone_in_hand_heuristic = heu_guard
            try:
                states = orig_update(self, *args, **kwargs)
            finally:
                pp._near_wrist = orig_near
                pp._phone_in_hand_heuristic = orig_heu

            # pós: se in_hand mas todas phones owned são headset → forçar down
            # (cobre temporal hold)
            phone_boxes = kwargs.get("phone_boxes") or []
            for st in states:
                if not getattr(st, "phone_in_hand", False):
                    continue
                pid = st.person_track_id
                face = face_bboxes.get(pid)
                # se QUALQUER phone lateral-tall-aligned existe, e reasons só wrist/hold/heu
                reasons = list(st.reasons or [])
                soft = all(
                    any(
                        k in r
                        for k in (
                            "phone_near_wrist",
                            "in_hand_temporal_hold",
                            "phone_in_hand_heuristic",
                        )
                    )
                    or r.startswith("near_dist")
                    for r in reasons
                ) if reasons else False
                # mais simples: se há phone com headset geom próximo, downgrade
                has_headset = False
                for ph in phone_boxes:
                    bb = ph[:4]
                    for f in face_bboxes.values():
                        if _headset_geom(pp, bb, f):
                            has_headset = True
                            break
                if has_headset:
                    # só downgrade se não há raised_to_face
                    if not any("raised" in r for r in reasons):
                        st.phone_in_hand = False
                        if st.interaction_level in (
                            "phone_in_hand",
                            "possible_phone_interaction",
                            "probable_phone_interaction",
                        ):
                            st.interaction_level = (
                                "phone_near_person" if st.phone_near_person else "phone_visible"
                            )
                        st.reasons = list(reasons) + ["blocked_headset_geom"]
                        self._in_hand_since.pop(pid, None)
                        self._in_hand_last_seen.pop(pid, None)
            return states

        pp.PersonPhoneAssociator.update = update
        return

    if name == "sibling_or_drop_hw_2.20":
        def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
            kept = o["filter"](phones, dets_debug, rejected, person_boxes, wrists=wrists)
            ar_rej = [
                r
                for r in rejected
                if str(r.get("reject_reason") or "") == "aspect_ratio_unlikely_phone"
            ]
            out, dbg = [], []
            for i, ph in enumerate(kept):
                hw = ph[3] / max(float(ph[2]), 1.0)
                drop = False
                reason = None
                if hw >= 2.20:
                    drop = True
                    reason = "aspect_tall_ge_2.20"
                elif hw >= 2.15:
                    for r in ar_rej:
                        if _iou(ph, r.get("bbox") or [0, 0, 0, 0]) >= 0.10:
                            drop = True
                            reason = "sibling_aspect_ratio_unlikely_phone"
                            break
                if drop:
                    rej = dict(dets_debug[i] if i < len(dets_debug) else {"bbox": list(ph[:4])})
                    rej["reject_reason"] = reason
                    rejected.append(rej)
                    continue
                out.append(ph)
                if i < len(dets_debug):
                    dbg.append(dets_debug[i])
            dets_debug[:] = dbg
            return out
        py._filter_phones_with_person_context = filt
        return

    if name == "combo_strong":
        install("sibling_or_drop_hw_2.20")
        # layer assoc on top without resetting filter
        import app.vision.phone_yolo as py2
        import app.vision.person_phone as pp2
        saved_filt = py2._filter_phones_with_person_context
        install("assoc_block_all_inhand_headset")
        py2._filter_phones_with_person_context = saved_filt
        return

    raise ValueError(name)


def run_one(video: Path, sample_hz: float = 2.0) -> List[dict]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack
    from app.vision.phone_yolo import get_phone_detector_debug

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
    every = max(1, int(round(fps / max(sample_hz, 0.1))))
    samples = []
    idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if idx % every == 0:
            t = idx / fps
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
            tr = tracks[0] if tracks else {}
            phone = tr.get("phone") or {}
            dbg = {}
            try:
                dbg = get_phone_detector_debug() or {}
            except Exception:
                pass
            samples.append(
                {
                    "t": round(t, 3),
                    "phone_state": phone.get("state") if isinstance(phone, dict) else phone,
                    "phone_reasons": list((phone or {}).get("reasons") or [])
                    if isinstance(phone, dict)
                    else [],
                    "n_dets": len(dbg.get("detections") or []),
                    "n_rej": len(dbg.get("rejected_detections") or []),
                    "rej_reasons": [
                        str(r.get("reject_reason"))
                        for r in (dbg.get("rejected_detections") or [])[:5]
                        if isinstance(r, dict)
                    ],
                }
            )
        idx += 1
    cap.release()
    return samples


def pack(samples, t0=None, t1=None):
    rows = samples
    if t0 is not None:
        rows = [r for r in samples if t0 <= float(r["t"]) < t1]
    states = Counter(r.get("phone_state") for r in rows)
    promo = sum(1 for r in rows if r.get("phone_state") in PROMO)
    reasons = Counter()
    for r in rows:
        if r.get("phone_state") in PROMO:
            for x in r.get("phone_reasons") or []:
                reasons[str(x).split("=")[0]] += 1
    return {
        "n": len(rows),
        "promo": promo,
        "states": states.most_common(6),
        "promo_reasons": reasons.most_common(8),
    }


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cands = [
        "baseline",
        "drop_hw_ge_2.15_always",
        "sibling_or_drop_hw_2.20",
        "assoc_block_all_inhand_headset",
        "combo_strong",
    ]
    videos = {
        "C_fone_rep2.mp4": None,
        "P1-P5.mp4": [("P1", 0, 11.5), ("P2", 11.5, 21), ("P3", 21, 23), ("P4", 23, 40)],
        "E_mesa_uso.mp4": [("E3", 43.5, 75), ("E1", 0, 36)],
    }
    matrix = {}
    for cand in cands:
        print(f"\n===== {cand} =====", flush=True)
        install(cand)
        matrix[cand] = {}
        for vn, phases in videos.items():
            samples = run_one(INPUT / vn, 2.0)
            if phases is None:
                matrix[cand][vn] = {"all": pack(samples)}
                print(f"  {vn} promo={matrix[cand][vn]['all']['promo']} "
                      f"reasons={matrix[cand][vn]['all']['promo_reasons'][:4]}", flush=True)
            else:
                matrix[cand][vn] = {ph: pack(samples, a, b) for ph, a, b in phases}
                print(
                    "  "
                    + " ".join(f"{ph}={matrix[cand][vn][ph]['promo']}" for ph, *_ in phases),
                    flush=True,
                )
    path = OUT / "LIVE_CANDIDATE_MATRIX_V2.json"
    path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8")
    print("WROTE", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
