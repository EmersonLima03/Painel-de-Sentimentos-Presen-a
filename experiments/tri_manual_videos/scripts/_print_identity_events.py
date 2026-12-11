#!/usr/bin/env python3
import json
from pathlib import Path

base = Path(__file__).resolve().parents[1] / "output" / "identity_real_e2e"
for stem in [
    "BASELINE_EXseria",
    "STAGE2_HEADDOWN_rosto_invisivel_corpo_presente",
    "STAGE2_Iperfil",
    "STAGE2_L_uma_mao_cobrindo_rosto",
    "STAGE2_K_duas_maos_cobrindo_rosto",
]:
    d = json.loads((base / f"{stem}.json").read_text(encoding="utf-8"))
    print("====", stem)
    for e in d.get("events") or []:
        if e.get("event") in (
            "student_id_changed",
            "identity_state_changed",
            "face_confirmed_changed",
            "tracking_state_changed",
            "person_track_id_changed",
        ):
            print(e)
    if "HEADDOWN" in stem:
        for want in [0, 7, 8, 10, 25, 40, 48, 50, 52]:
            rows = [s for s in d["samples"] if abs(s["t"] - want) < 0.3]
            if rows:
                s = rows[0]
                print(
                    f"  t={s['t']} sid={s['student_id']} id={s['identity_state']} "
                    f"fc={s['face_confirmed']} match={s['best_match_student_id']}:{s['best_match_confidence']} "
                    f"track={s['tracking_state']}"
                )
