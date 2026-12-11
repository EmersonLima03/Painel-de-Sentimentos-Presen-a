#!/usr/bin/env python3
import json
from pathlib import Path
from collections import Counter

OUT = Path("experiments/tri_manual_videos/output")

d = json.loads((OUT / "C_fone_rep2_raw_new6_official.json").read_text(encoding="utf-8"))
rows = d["samples"]
print("==== C_fone_rep2 details ====")
for r in rows:
    if abs(r["t"] - 8.5) < 0.1 or abs(r["t"] - 15.0) < 0.1 or abs(r["t"] - 20.0) < 0.1 or abs(r["t"] - 30.0) < 0.1:
        print(
            "t", r["t"], "state", r["phone_state"], "conf", r.get("phone_confidence"),
            "reasons", r.get("phone_reasons"), "raw_n", r.get("raw_det_count"),
            "raw", r.get("raw_dets_sample"), "bbox", r.get("phone_bbox"),
            "rej", (r.get("rejected_sample") or [])[:2],
        )

d = json.loads((OUT / "HEADDOWN_rosto_invisivel_corpo_presente_raw_new6_official.json").read_text(encoding="utf-8"))
rows = d["samples"]
print("==== HEADDOWN details ====")
for r in rows:
    if r["t"] in {0.0, 6.0, 8.0, 10.0, 20.0, 30.0, 40.0, 48.0, 50.0, 54.0} or abs(r["t"] - 10.0) < 0.05:
        print(
            f"t={r['t']} faces={r['n_faces']} body_det={r['body_detected']} body_obs={r['body_observable']} "
            f"face_obs={r['face_observable']} head={r['head_state']} occ={r['occlusion_state']} "
            f"phone={r['phone_state']} id={r['identity_state']} face_vis={r['face_visible']} "
            f"lm={r['landmarks_status']} q={r['quality_status']} tid={r['person_track_id']}"
        )
print("body_detected", Counter(str(r.get("body_detected")) for r in rows))
print("face_observable", Counter(str(r.get("face_observable")) for r in rows))
print("zero_face_ts", [r["t"] for r in rows if int(r.get("n_faces") or 0) == 0])
print("head_down_ts", [(r["t"], r["head_state"]) for r in rows if "head_down" in str(r.get("head_state") or "")])

# L parcial landmarks during chin hand
d = json.loads((OUT / "L_mao_parcial_rosto_raw_new6_official.json").read_text(encoding="utf-8"))
rows = d["samples"]
print("==== L parcial mid ====")
for r in rows:
    if 10 <= r["t"] <= 20 and abs(r["t"] % 2) < 0.1:
        print(f"t={r['t']} faces={r['n_faces']} hands={r['hands_state']} occ={r['occlusion_state']} lm={r['landmarks_status']} lq={r['landmarks_quality']} q={r['quality_status']} ear={r['ear']}")
