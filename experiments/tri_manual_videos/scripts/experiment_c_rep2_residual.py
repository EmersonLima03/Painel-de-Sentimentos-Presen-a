#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Inspeciona residual C_rep2 sob drop_hw>=2.15 + bloqueio raised lateral-tall."""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "c_rep2_diag"

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"

PROMO = {
    "phone_in_hand",
    "possible_phone_interaction",
    "probable_phone_interaction",
}


def main():
    import app.vision.phone_yolo as py
    import app.vision.person_phone as pp
    from app.config import reload_settings
    from app.pipeline.analytics_track import RealtimeAnalyticsEngine
    from app.vision.detector import YuNetDetector
    from app.vision.tracking_types import PersonTrack
    from app.vision.phone_yolo import get_phone_detector_debug

    orig_filter = py._filter_phones_with_person_context
    orig_raised = pp._phone_raised_to_face
    orig_update = pp.PersonPhoneAssociator.update

    def filt(phones, dets_debug, rejected, person_boxes, wrists=None):
        kept = orig_filter(phones, dets_debug, rejected, person_boxes, wrists=wrists)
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

    def raised_guard(phone, face, person):
        # se lateral e area pequena típica de earcup fragment → never raised
        if face is not None and pp._phone_lateral_to_face(phone, face):
            return False
        x, y, w, h = phone[:4]
        hw = h / max(float(w), 1.0)
        area_ratio = (w * h) / max(1.0, person[2] * person[3])
        # fragmentos residuais do fone após filtro tall
        if hw >= 1.9 and area_ratio < 0.05 and face is not None:
            fcy = face[1] + face[3] / 2.0
            pcy = y + h / 2.0
            dy = abs(pcy - fcy) / max(float(face[3]), 1.0)
            if dy < 0.25:
                return False
        return orig_raised(phone, face, person)

    # also clear temporal hold more aggressively: zero clear by wrapping update
    def update(self, *args, **kwargs):
        # temporarily shorter clear hold
        old = self.clear_hold_seconds
        self.clear_hold_seconds = 0.0
        try:
            return orig_update(self, *args, **kwargs)
        finally:
            self.clear_hold_seconds = old

    mode = sys.argv[1] if len(sys.argv) > 1 else "drop_only"
    py._filter_phones_with_person_context = filt
    if mode in ("drop_raised", "drop_raised_nohold"):
        pp._phone_raised_to_face = raised_guard
    if mode == "drop_raised_nohold":
        pp.PersonPhoneAssociator.update = update

    settings = reload_settings()
    eng = RealtimeAnalyticsEngine(settings)
    detector = YuNetDetector(score_threshold=0.35)
    cap = cv2.VideoCapture(str(INPUT / "C_fone_rep2.mp4"))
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
            try:
                faces = [
                    (float(d.bbox[0]), float(d.bbox[1]), float(d.bbox[2]), float(d.bbox[3]))
                    for d in detector.detect_detailed(frame)
                ]
            except Exception:
                faces = []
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
            dbg = get_phone_detector_debug() or {}
            dets = []
            for d in dbg.get("detections") or []:
                if not isinstance(d, dict):
                    continue
                bb = d.get("bbox") or [0, 0, 0, 0]
                w, h = float(bb[2]), float(bb[3])
                dets.append(
                    {
                        "conf": d.get("confidence"),
                        "bbox": bb,
                        "hw": round(h / max(w, 1.0), 3),
                        "source": d.get("source"),
                        "held": d.get("held"),
                        "area_person": round((w * h) / max(1.0, pb[2] * pb[3]), 4),
                    }
                )
            st = phone.get("state") if isinstance(phone, dict) else phone
            row = {
                "t": round(t, 3),
                "phone_state": st,
                "phone_reasons": list((phone or {}).get("reasons") or [])
                if isinstance(phone, dict)
                else [],
                "n_dets": len(dets),
                "dets": dets,
                "rej": [
                    {
                        "reason": r.get("reject_reason"),
                        "hw": r.get("height_width_ratio"),
                        "bbox": r.get("bbox"),
                    }
                    for r in (dbg.get("rejected_detections") or [])
                    if isinstance(r, dict)
                ][:6],
            }
            samples.append(row)
            if st in PROMO:
                print(
                    f"PROMO t={t:.2f} {st} reasons={row['phone_reasons']} "
                    f"dets={dets} nrej={len(row['rej'])}",
                    flush=True,
                )
        idx += 1
    cap.release()
    promo = [s for s in samples if s["phone_state"] in PROMO]
    print(f"MODE={mode} promo={len(promo)}/{len(samples)}")
    (OUT / f"residual_{mode}.json").write_text(
        json.dumps({"mode": mode, "promo": promo, "n": len(samples)}, indent=2),
        encoding="utf-8",
    )
    # restore
    py._filter_phones_with_person_context = orig_filter
    pp._phone_raised_to_face = orig_raised
    pp.PersonPhoneAssociator.update = orig_update
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
