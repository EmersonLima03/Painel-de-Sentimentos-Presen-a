#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import json
from collections import Counter
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "output" / "headdown_real_tracker" / "HEADDOWN_REAL_TRACKER.json"
d = json.loads(p.read_text(encoding="utf-8"))
win = [s for s in d["samples"] if 6 <= s["t"] <= 50]
print("n", len(win))
print("head", Counter(s["head_state"] for s in win).most_common())
print("fv", Counter(s["face_visible"] for s in win).most_common())
print("eyes", Counter(s["eyes_observable"] for s in win).most_common())
print("faces", Counter(s["n_faces_yunet"] for s in win).most_common())
print("q", Counter(s["quality_status"] for s in win).most_common())
print("occ", Counter(s.get("face_occlusion") for s in win).most_common())
print("reasons", Counter(tuple(s.get("head_reasons") or []) for s in win).most_common(20))

prev = None
resets = []
for s in d["samples"]:
    st = s.get("head_state")
    if prev and "head_down" in str(prev) and (not st or "head_down" not in str(st)):
        resets.append(
            {
                "t": s["t"],
                "from": prev,
                "to": st,
                "hr": s.get("head_reasons"),
                "fv": s.get("face_visible"),
                "eyes": s.get("eyes_observable"),
                "nf": s.get("n_faces_yunet"),
                "occ": s.get("face_occlusion"),
                "q": s.get("quality_status"),
            }
        )
    prev = st
print("RESETS from hd:", len(resets))
for r in resets:
    print(r)

print("--- timeline 6-50 ---")
for s in win:
    print(
        f"t={s['t']:5.1f} fv={s['face_visible']} eyes={s['eyes_observable']} "
        f"nf={s['n_faces_yunet']} q={s['quality_status']} head={s['head_state']} "
        f"occ={s.get('face_occlusion')} hr={s.get('head_reasons')}"
    )
