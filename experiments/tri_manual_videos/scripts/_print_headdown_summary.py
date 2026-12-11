#!/usr/bin/env python3
import json
from pathlib import Path

p = Path("experiments/tri_manual_videos/output/headdown_real_tracker/HEADDOWN_REAL_TRACKER.json")
d = json.loads(p.read_text(encoding="utf-8"))
s = d["summary"]
samples = d["samples"]
print("META", json.dumps(d["meta"], indent=2))
print("---SUMMARY---")
print(json.dumps(s, indent=2, ensure_ascii=False, default=str))
print("---TIMELINE---")
for r in samples:
    tid = str(r.get("person_track_id") or "-")[:36]
    print(
        f"t={r['t']:5.1f} tid={tid:36} nraw={r.get('n_person_tracks_raw')} "
        f"tr={r.get('tracking_state')} faces={r.get('n_faces_yunet')} body={r.get('body_detected')} "
        f"head={str(r.get('head_state')):22} drow={str(r.get('drowsiness')):22} "
        f"id={r.get('identity_state')} q={r.get('quality_status')} "
        f"fv={r.get('face_visible')} eyes={r.get('eyes_observable')} "
        f"occ={r.get('face_occlusion')} phone={r.get('phone_state')}"
    )
