#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Validação LIVE (monkeypatch) dos candidatos C_fone_rep2.
NÃO altera arquivos oficiais — só patches em memória + saída em c_rep2_diag/.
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

PHASES = {
    "P1-P5.mp4": [
        ("P1", 0.0, 11.5),
        ("P2", 11.5, 21.0),
        ("P3", 21.0, 23.0),
        ("P4", 23.0, 40.0),
    ],
    "E_mesa_uso.mp4": [
        ("E1", 0.0, 36.0),
        ("E2", 36.0, 43.5),
        ("E3", 43.5, 75.0),
        ("E4", 75.0, 100.4),
    ],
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


def _make_sibling_filter(orig_filter):
    def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
        kept = orig_filter(phones, dets_debug, rejected, person_boxes, wrists=wrists)
        ar_rej = [
            r
            for r in rejected
            if str(r.get("reject_reason") or "") == "aspect_ratio_unlikely_phone"
        ]
        out = []
        out_dbg = []
        for i, ph in enumerate(kept):
            _x, _y, w, h, _conf = ph
            hw = h / max(float(w), 1.0)
            drop = False
            if hw >= 2.15:
                for r in ar_rej:
                    rb = r.get("bbox") or [0, 0, 0, 0]
                    if _iou(ph, rb) >= 0.15:
                        drop = True
                        rej = dict(
                            dets_debug[i] if i < len(dets_debug) else {"bbox": list(ph[:4])}
                        )
                        rej["reject_reason"] = "sibling_aspect_ratio_unlikely_phone"
                        rejected.append(rej)
                        break
            if drop:
                continue
            out.append(ph)
            if i < len(dets_debug):
                out_dbg.append(dets_debug[i])
        dets_debug[:] = out_dbg
        return out

    return filt


def _make_assoc_headset(pp, orig_update):
    def _headset_geom(phone, face) -> bool:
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

    def update(self, *args, **kwargs):
        face_bboxes = kwargs.get("face_bboxes") or {}
        orig_near = pp._near_wrist

        def near_wrist_guard(phone, wrist, person):
            if not orig_near(phone, wrist, person):
                return False
            for face in face_bboxes.values():
                if _headset_geom(phone, face):
                    return False
            return True

        pp._near_wrist = near_wrist_guard
        try:
            return orig_update(self, *args, **kwargs)
        finally:
            pp._near_wrist = orig_near

    return update


def install_candidate(name: str) -> None:
    """Monkeypatch phone_yolo pós-filtro / association."""
    import app.vision.phone_yolo as py
    import app.vision.person_phone as pp

    if not hasattr(install_candidate, "_orig"):
        install_candidate._orig = {
            "filter": py._filter_phones_with_person_context,
            "plausible": py._bbox_plausible,
            "assoc_cls": pp.PersonPhoneAssociator,
            "assoc_update": pp.PersonPhoneAssociator.update,
        }

    orig_filter = install_candidate._orig["filter"]
    orig_plausible = install_candidate._orig["plausible"]
    cls = install_candidate._orig["assoc_cls"]
    orig_update = install_candidate._orig["assoc_update"]

    py._bbox_plausible = orig_plausible
    py._filter_phones_with_person_context = orig_filter
    cls.update = orig_update

    if name == "baseline":
        return

    if name == "max_hw_2.20":

        def plausible(w, h, *, max_tall_ratio, max_wide_ratio):
            return orig_plausible(
                w,
                h,
                max_tall_ratio=min(float(max_tall_ratio), 2.20),
                max_wide_ratio=max_wide_ratio,
            )

        py._bbox_plausible = plausible
        return

    if name == "sibling_AR_hw>=2.15":
        py._filter_phones_with_person_context = _make_sibling_filter(orig_filter)
        return

    if name == "assoc_headset_geom":
        cls.update = _make_assoc_headset(pp, orig_update)
        return

    if name == "combo_filter_or_assoc":
        py._filter_phones_with_person_context = _make_sibling_filter(orig_filter)
        cls.update = _make_assoc_headset(pp, orig_update)
        return

    raise ValueError(name)


def summarize(samples: List[dict], phases: Optional[List[Tuple[str, float, float]]] = None) -> Dict[str, Any]:
    def pack(rows):
        states = Counter(r.get("phone_state") or "none" for r in rows)
        promo = sum(1 for r in rows if r.get("phone_state") in PROMO)
        near = sum(1 for r in rows if r.get("phone_state") == "phone_near_person")
        wrist = sum(
            1
            for r in rows
            if any("phone_near_wrist" in str(x) for x in (r.get("phone_reasons") or []))
        )
        return {
            "n": len(rows),
            "promo": promo,
            "near": near,
            "wrist_reason": wrist,
            "states": states.most_common(8),
        }

    if not phases:
        return {"all": pack(samples)}
    out = {}
    for name, t0, t1 in phases:
        rows = [r for r in samples if t0 <= float(r.get("t") or 0) < t1]
        out[name] = pack(rows)
    out["all"] = pack(samples)
    return out


def run_one(video: Path, sample_hz: float = 2.0) -> List[dict]:
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"fail open {video}")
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
            samples.append(
                {
                    "t": round(t, 3),
                    "phone_state": phone.get("state") if isinstance(phone, dict) else phone,
                    "phone_reasons": list((phone or {}).get("reasons") or [])
                    if isinstance(phone, dict)
                    else [],
                }
            )
        idx += 1
    cap.release()
    return samples


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    videos = [
        "C_fone_rep2.mp4",
        "C_fone_rep3.mp4",
        "FoneGrande.mp4",
        "P1-P5.mp4",
        "P5_idle_pickup.mp4",
        "E_mesa_uso.mp4",
    ]
    candidates = [
        "baseline",
        "max_hw_2.20",
        "sibling_AR_hw>=2.15",
        "assoc_headset_geom",
        "combo_filter_or_assoc",
    ]
    # discover associator class name first
    import app.vision.person_phone as pp

    print("person_phone classes:", [a for a in dir(pp) if "Phone" in a or "phone" in a])

    matrix: Dict[str, Any] = {}
    for cand in candidates:
        print(f"\n===== CANDIDATE {cand} =====")
        install_candidate(cand)
        matrix[cand] = {}
        for vn in videos:
            vp = INPUT / vn
            if not vp.is_file():
                matrix[cand][vn] = {"missing": True}
                continue
            t0 = time.time()
            samples = run_one(vp, sample_hz=2.0)
            summ = summarize(samples, PHASES.get(vn))
            matrix[cand][vn] = {"wall_s": round(time.time() - t0, 1), **summ}
            # compact print
            if vn == "P1-P5.mp4":
                print(
                    f"  {vn}: P1 promo={summ.get('P1',{}).get('promo')} "
                    f"P2={summ.get('P2',{}).get('promo')} "
                    f"P3={summ.get('P3',{}).get('promo')} "
                    f"P4={summ.get('P4',{}).get('promo')}"
                )
            elif vn == "E_mesa_uso.mp4":
                print(
                    f"  {vn}: E3 promo={summ.get('E3',{}).get('promo')} "
                    f"E4={summ.get('E4',{}).get('promo')} "
                    f"E1={summ.get('E1',{}).get('promo')}"
                )
            else:
                print(
                    f"  {vn}: promo={summ['all']['promo']} wrist={summ['all']['wrist_reason']} "
                    f"states={summ['all']['states'][:4]}"
                )

    path = OUT / "LIVE_CANDIDATE_MATRIX.json"
    path.write_text(json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\nWROTE", path)

    # risk table
    print("\n=== RISK (promo counts) ===")
    header = ["cand", "C2", "C3", "FG", "P1", "P2", "P3", "P4", "P5", "E3", "E1"]
    print(" | ".join(header))
    for cand in candidates:
        m = matrix[cand]
        row = [
            cand[:18],
            str(m.get("C_fone_rep2.mp4", {}).get("all", {}).get("promo")),
            str(m.get("C_fone_rep3.mp4", {}).get("all", {}).get("promo")),
            str(m.get("FoneGrande.mp4", {}).get("all", {}).get("promo")),
            str(m.get("P1-P5.mp4", {}).get("P1", {}).get("promo")),
            str(m.get("P1-P5.mp4", {}).get("P2", {}).get("promo")),
            str(m.get("P1-P5.mp4", {}).get("P3", {}).get("promo")),
            str(m.get("P1-P5.mp4", {}).get("P4", {}).get("promo")),
            str(m.get("P5_idle_pickup.mp4", {}).get("all", {}).get("promo")),
            str(m.get("E_mesa_uso.mp4", {}).get("E3", {}).get("promo")),
            str(m.get("E_mesa_uso.mp4", {}).get("E1", {}).get("promo")),
        ]
        print(" | ".join(row))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
