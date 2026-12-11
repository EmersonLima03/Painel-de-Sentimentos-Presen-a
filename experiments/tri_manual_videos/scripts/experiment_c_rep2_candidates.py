#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Experimentos in-memory para C_fone_rep2 — NÃO altera código oficial.
Reaplica detecção+associação com filtros candidatos sobre as detecções já gravadas
e, quando preciso, reprocessa vídeos com monkeypatch.
"""

from __future__ import annotations

import json
import os
import sys
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import cv2

ROOT = Path(__file__).resolve().parents[1]
PRESENCA = ROOT.parents[1]
INPUT = ROOT / "input"
OUT = ROOT / "output" / "c_rep2_diag"
DIAG = OUT

sys.path.insert(0, str(PRESENCA))
os.chdir(PRESENCA)
os.environ.pop("EXPRESSION_EMOTION_BACKEND", None)
os.environ["PRESENCA_CONFIG_OVERLAY"] = "config.tri.yaml"


def iou(a, b):
    ax, ay, aw, ah = a[:4]
    bx, by, bw, bh = b[:4]
    x1, y1 = max(ax, bx), max(ay, by)
    x2, y2 = min(ax + aw, bx + bw), min(ay + ah, by + bh)
    inter = max(0, x2 - x1) * max(0, y2 - y1)
    if inter <= 0:
        return 0.0
    return inter / max(1.0, aw * ah + bw * bh - inter)


def candidate_filter(name: str) -> Callable:
    """Retorna função (det_dict, face, person, rejected_ar) -> keep:bool."""

    def always(d, face, person, rej):
        return True

    def max_hw_2_20(d, face, person, rej):
        return float(d.get("aspect_hw") or 0) < 2.20

    def max_hw_2_25(d, face, person, rej):
        return float(d.get("aspect_hw") or 0) < 2.25

    def sibling_ar_and_hw(d, face, person, rej):
        # se há rejeição AR no mesmo frame com IoU>0.2 e hw>=2.15 → drop
        hw = float(d.get("aspect_hw") or 0)
        if hw < 2.15:
            return True
        bb = d.get("bbox") or [0, 0, 0, 0]
        for r in rej or []:
            rb = r.get("bbox") or [0, 0, 0, 0]
            if iou(bb, rb) >= 0.15 and hw >= 2.15:
                return False
        return True

    def lateral_tall_aligned(d, face, person, rej):
        # headset: lateral + alto + quase alinhado à altura do rosto
        hw = float(d.get("aspect_hw") or 0)
        if not d.get("lateral_to_face"):
            return True
        if hw < 2.15:
            return True
        dy = d.get("dy_face_norm")
        if dy is not None and float(dy) < 0.08:
            return False
        return True

    def combo_sibling_or_aligned(d, face, person, rej):
        if not sibling_ar_and_hw(d, face, person, rej):
            return False
        if not lateral_tall_aligned(d, face, person, rej):
            return False
        return True

    def assoc_block_wrist_if_headset_geom(d, face, person, rej):
        # usado só na associação: se geom de headset, não conta como det válida
        return lateral_tall_aligned(d, face, person, rej) and sibling_ar_and_hw(d, face, person, rej)

    return {
        "baseline": always,
        "max_hw_2.20": max_hw_2_20,
        "max_hw_2.25": max_hw_2_25,
        "sibling_AR_and_hw>=2.15": sibling_ar_and_hw,
        "lateral_tall_dy<0.08": lateral_tall_aligned,
        "combo_sibling_OR_aligned": combo_sibling_or_aligned,
        "assoc_geom_headset_block": assoc_block_wrist_if_headset_geom,
    }[name]


def simulate_on_diag_rows(rows: List[dict], filt_name: str) -> Dict[str, Any]:
    """Aproxima efeito: se nenhuma det passa no filtro, conta como not_detected."""
    filt = candidate_filter(filt_name)
    states = []
    for r in rows:
        kept = []
        for d in r.get("detections") or []:
            if filt(d, None, None, r.get("rejected_ar") or d.get("rejected_ar_same_frame")):
                kept.append(d)
        if not kept:
            states.append("not_detected")
        else:
            # se havia promoção e ainda há det, assume mesmo estado (conservador p/ FN)
            st = r.get("phone_state") or "not_detected"
            if st in ("phone_in_hand", "possible_phone_interaction", "probable_phone_interaction", "phone_near_person"):
                states.append(st)
            elif kept:
                states.append(st if st != "not_detected" else "phone_visible")
            else:
                states.append("not_detected")
    promo = sum(
        1
        for s in states
        if s in ("phone_in_hand", "possible_phone_interaction", "probable_phone_interaction")
    )
    near = sum(1 for s in states if s == "phone_near_person")
    return {
        "n": len(rows),
        "promo": promo,
        "near": near,
        "not_detected": sum(1 for s in states if s == "not_detected"),
        "states": Counter(states).most_common(6),
    }


def phase_rows(stem: str, phase: Optional[str] = None) -> List[dict]:
    path = DIAG / f"{stem}_diag_rows.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    if phase:
        rows = [r for r in rows if r.get("phase") == phase]
    return rows


def main():
    candidates = [
        "baseline",
        "max_hw_2.20",
        "max_hw_2.25",
        "sibling_AR_and_hw>=2.15",
        "lateral_tall_dy<0.08",
        "combo_sibling_OR_aligned",
    ]
    suites = {
        "C_rep2": phase_rows("C_fone_rep2"),
        "C_rep3": phase_rows("C_fone_rep3"),
        "FoneGrande": phase_rows("FoneGrande"),
        "P1": phase_rows("P1-P5", "P1"),
        "P2": phase_rows("P1-P5", "P2"),
        "P3": phase_rows("P1-P5", "P3"),
        "P4": phase_rows("P1-P5", "P4"),
        "P5": phase_rows("P5_idle_pickup"),
        "E3": phase_rows("E_mesa_uso", "E3"),
        "E4": phase_rows("E_mesa_uso", "E4"),
    }
    matrix = {}
    for cand in candidates:
        matrix[cand] = {}
        for name, rows in suites.items():
            if not rows:
                matrix[cand][name] = {"missing": True}
                continue
            matrix[cand][name] = simulate_on_diag_rows(rows, cand)
        print(cand, {k: v.get("promo") for k, v in matrix[cand].items()})

    (OUT / "CANDIDATE_MATRIX.json").write_text(
        json.dumps(matrix, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # avaliação de risco
    print("\n=== RISK ===")
    for cand in candidates:
        c2 = matrix[cand]["C_rep2"].get("promo", 0)
        p1 = matrix[cand]["P1"].get("promo", 0)
        p1b = matrix["baseline"]["P1"].get("promo", 0)
        e3 = matrix[cand]["E3"].get("promo", 0)
        e3b = matrix["baseline"]["E3"].get("promo", 0)
        p2 = matrix[cand]["P2"].get("promo", 0)
        p2b = matrix["baseline"]["P2"].get("promo", 0)
        ok_c = c2 == 0
        ok_p = p1 >= max(1, int(p1b * 0.7))  # preserve majority of P1 promo
        ok_e = e3 >= max(1, int(e3b * 0.7))
        ok_p2 = p2 >= max(0, int(p2b * 0.7))
        print(
            f"{cand}: C_fp_promo={c2} P1 {p1}/{p1b} P2 {p2}/{p2b} E3 {e3}/{e3b} "
            f"fix_C={ok_c} keep_P1={ok_p} keep_P2={ok_p2} keep_E3={ok_e}"
        )
    print("WROTE", OUT / "CANDIDATE_MATRIX.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
