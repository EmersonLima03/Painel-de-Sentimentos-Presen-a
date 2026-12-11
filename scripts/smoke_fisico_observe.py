"""Smoke físico Sentimentos — amostragem timed de debug-snapshot + live APIs.

NÃO altera TRI. Apenas observa e grava evidências.
Requer pessoa real executando as poses conforme instruções impressas.
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments" / "tri_live_monitor" / "output" / "_observe"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:8000"

# Tempos (s): prep + hold + clear — sem alterar holds do TRI
SCENARIOS = [
    {
        "id": "B",
        "label": "B — garrafa escura/térmica",
        "instruction": "Segure garrafa escura/térmica visível (NÃO celular). Mantenha.",
        "prep_s": 5,
        "hold_s": 20,
        "clear_s": 8,
        "expect_domain": "phone",
        "forbid_phone_probable": True,
    },
    {
        "id": "D",
        "label": "D — celular real na mão",
        "instruction": "Celular real na mão, uso aparente. Mantenha ~20s.",
        "prep_s": 5,
        "hold_s": 22,
        "clear_s": 10,
        "expect_phone": True,
    },
    {
        "id": "E3",
        "label": "E3 — celular na frente do rosto",
        "instruction": "Celular na frente do rosto (como selfie/mensagem). Mantenha.",
        "prep_s": 5,
        "hold_s": 20,
        "clear_s": 10,
        "expect_phone": True,
    },
    {
        "id": "E4",
        "label": "E4 — celular no peito",
        "instruction": "Celular apoiado no peito/torso, visível. Mantenha.",
        "prep_s": 5,
        "hold_s": 20,
        "clear_s": 10,
        "expect_phone": True,
    },
    {
        "id": "P5",
        "label": "P5 - mesa -> pegar",
        "instruction": "Celular na mesa 5s, depois PEGUE e use. Depois guarde.",
        "prep_s": 6,
        "hold_s": 25,
        "clear_s": 10,
        "expect_phone": True,
    },
    {
        "id": "F",
        "label": "F — digitar ≠ sono",
        "instruction": "Digite olhando a tela (olhos abertos). NÃO feche os olhos.",
        "prep_s": 5,
        "hold_s": 20,
        "clear_s": 8,
        "forbid_drowsiness": True,
    },
    {
        "id": "G",
        "label": "G — olhos fechados",
        "instruction": "Feche os olhos e mantenha (sono aparente).",
        "prep_s": 5,
        "hold_s": 20,
        "clear_s": 10,
        "expect_drowsiness": True,
    },
    {
        "id": "L",
        "label": "L — mão no queixo ≠ oclusão",
        "instruction": "Mão no queixo/bochecha (pensativo). NÃO cobrir o rosto inteiro.",
        "prep_s": 5,
        "hold_s": 18,
        "clear_s": 8,
        "forbid_occlusion": True,
    },
]


def get_json(path: str):
    r = httpx.get(BASE + path, timeout=25)
    r.raise_for_status()
    return r.json()


def extract_signals(snap: dict) -> dict:
    tracks = snap.get("tracks") or []
    phones = snap.get("phones") or []
    signals = snap.get("signals") or []
    phone_states = []
    drow_states = []
    pose_states = []
    occ_states = []
    active_events = []
    for t in tracks:
        ph = t.get("phone") or {}
        dr = t.get("drowsiness") or {}
        po = t.get("pose") or t.get("body_pose") or {}
        oc = t.get("occlusion") or t.get("face_occlusion") or {}
        phone_states.append(ph.get("state") or ph.get("label"))
        drow_states.append(dr.get("state"))
        pose_states.append(po.get("state") or po.get("label"))
        occ_states.append(oc.get("state") or oc.get("label"))
        for ev in t.get("active_events") or []:
            active_events.append(ev)
    # also top-level phones list
    for p in phones if isinstance(phones, list) else []:
        if isinstance(p, dict):
            phone_states.append(p.get("state") or p.get("label"))
    return {
        "visible_people": snap.get("visible_people"),
        "recognized_people": snap.get("recognized_people"),
        "n_tracks": len(tracks),
        "phone_states": [x for x in phone_states if x],
        "drowsiness_states": [x for x in drow_states if x],
        "pose_states": [x for x in pose_states if x],
        "occlusion_states": [x for x in occ_states if x],
        "active_events": active_events,
        "camera_status": snap.get("camera_status"),
        "camera_signal": snap.get("camera_signal"),
        "attention_index": snap.get("attention_index"),
        "apparent_climate": snap.get("apparent_climate"),
        "live_event_buffer_n": len(snap.get("live_event_buffer") or []),
    }


def sample_window(tag: str, seconds: int, interval: float = 1.0) -> list[dict]:
    samples = []
    end = time.time() + seconds
    i = 0
    while time.time() < end:
        try:
            snap = get_json("/api/v1/live/debug-snapshot")
            live = get_json("/api/v1/live/status")
            summary = get_json("/api/v1/live/classroom-summary")
            row = {
                "i": i,
                "t": datetime.now(timezone.utc).isoformat(),
                "signals": extract_signals(snap),
                "session_id": (live.get("session") or {}).get("session_id"),
                "summary": {
                    "visible": summary.get("visible_people"),
                    "attention": summary.get("attention_index"),
                    "climate": summary.get("apparent_climate"),
                },
            }
            samples.append(row)
            (OUT / f"{tag}_sample_{i:03d}.json").write_text(
                json.dumps({"signals": row["signals"], "summary": row["summary"]}, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as e:
            samples.append({"i": i, "t": datetime.now(timezone.utc).isoformat(), "error": str(e)})
        i += 1
        time.sleep(interval)
    return samples


def aggregate(samples: list[dict]) -> dict:
    phones, drows, occs, events = [], [], [], []
    sessions = set()
    errors = 0
    for s in samples:
        if s.get("error"):
            errors += 1
            continue
        sig = s.get("signals") or {}
        phones.extend(sig.get("phone_states") or [])
        drows.extend(sig.get("drowsiness_states") or [])
        occs.extend(sig.get("occlusion_states") or [])
        events.extend(sig.get("active_events") or [])
        if s.get("session_id"):
            sessions.add(s["session_id"])
    def uniq(xs):
        return sorted({str(x) for x in xs if x})
    return {
        "n_samples": len(samples),
        "errors": errors,
        "phone_states_unique": uniq(phones),
        "drowsiness_unique": uniq(drows),
        "occlusion_unique": uniq(occs),
        "active_event_types": uniq(
            [(e.get("event_type") if isinstance(e, dict) else e) for e in events]
        ),
        "session_ids": sorted(sessions),
    }


def judge(scenario: dict, hold_agg: dict, clear_agg: dict) -> dict:
    """Classificação observacional — não altera expected do TRI."""
    notes = []
    result = "REVISAR"
    phones = " ".join(hold_agg.get("phone_states_unique") or []).lower()
    drows = " ".join(hold_agg.get("drowsiness_unique") or []).lower()
    occs = " ".join(hold_agg.get("occlusion_unique") or []).lower()
    evs = " ".join(hold_agg.get("active_event_types") or []).lower()

    if scenario.get("forbid_phone_probable"):
        bad = any(x in phones for x in ("probable", "possible")) or "phone" in evs
        result = "NÃO OBSERVADO_phone" if bad else "OBSERVADO_sem_phone"
        if bad:
            notes.append("garrafa pode ter gerado phone — revisar")
    if scenario.get("expect_phone"):
        ok = any(x in phones for x in ("possible", "probable", "in_hand", "phone")) or "phone" in evs
        result = "OBSERVADO_phone" if ok else "NÃO OBSERVADO_phone"
        # clear
        clear_p = " ".join(clear_agg.get("phone_states_unique") or []).lower()
        if ok and any(x in clear_p for x in ("probable", "possible")):
            notes.append("possível sticky no clear — revisar")
    if scenario.get("forbid_drowsiness"):
        bad = any(x in drows for x in ("possible_drowsiness", "probable_drowsiness", "drowsiness"))
        result = "NÃO OBSERVADO_ok" if not bad else "FALHOU_digitacao_como_sono"
        # user said don't use FALHOU in checklist - use NÃO OBSERVADO / REVISAR for product report use PASS/FAIL style in final table
        result = "OK_sem_sono" if not bad else "DIGITOU_VIROU_SONO"
    if scenario.get("expect_drowsiness"):
        ok = any(x in drows for x in ("possible_drowsiness", "probable_drowsiness", "drowsiness"))
        result = "OBSERVADO_sono" if ok else "NÃO OBSERVADO_sono"
    if scenario.get("forbid_occlusion"):
        bad = any(x in occs for x in ("occlusion", "occluded", "face_occlusion"))
        result = "OK_sem_oclusao" if not bad else "QUEIXO_VIROU_OCLUSAO"

    return {"result": result, "notes": notes, "hold": hold_agg, "clear": clear_agg}


def main(only: list[str] | None = None) -> None:
    print("=== SMOKE FISICO — prepare-se diante da camera USB ===")
    env = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "overlay": "config.tri.yaml",
        "runtime": "rtsp",
        "debug_snapshot": True,
    }
    try:
        health = get_json("/health")
        live = get_json("/api/v1/live/status")
        snap = get_json("/api/v1/live/debug-snapshot")
        env["health"] = {
            "status": health.get("status"),
            "cameras_online": health.get("cameras_online"),
            "simulation_mode": health.get("simulation_mode"),
        }
        env["session_id"] = (live.get("session") or {}).get("session_id")
        env["camera_status"] = live.get("camera_status") or snap.get("camera_status")
        env["camera_id"] = snap.get("camera_id")
        env["camera_signal"] = snap.get("camera_signal")
        env["visible_people_start"] = snap.get("visible_people")
    except Exception as e:
        env["boot_error"] = str(e)
        (OUT / "smoke_fisico_partial.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
        raise

    print(json.dumps(env, indent=2, ensure_ascii=True))
    print("Aguardando 5s para posicionamento...")
    time.sleep(5)

    results = []
    # merge prior results if resuming
    prior_path = OUT / "smoke_fisico_results_partial.json"
    if prior_path.exists() and only:
        try:
            prior = json.loads(prior_path.read_text(encoding="utf-8"))
            results.extend(prior.get("results") or [])
        except Exception:
            pass

    scenarios = SCENARIOS
    if only:
        scenarios = [s for s in SCENARIOS if s["id"] in only]

    for sc in scenarios:
        print("\n" + "=" * 60)
        label = sc["label"].encode("ascii", "replace").decode("ascii")
        instr = sc["instruction"].encode("ascii", "replace").decode("ascii")
        print(f"CENARIO {sc['id']}: {label}")
        print(f">>> {instr}")
        print(f"Prep {sc['prep_s']}s...")
        time.sleep(sc["prep_s"])
        print(f"HOLD {sc['hold_s']}s — mantenha a pose")
        hold = sample_window(f"{sc['id']}_hold", sc["hold_s"], interval=1.0)
        (OUT / f"{sc['id']}_hold_samples.json").write_text(
            json.dumps(hold, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"CLEAR {sc['clear_s']}s — volte ao normal")
        clear = sample_window(f"{sc['id']}_clear", sc["clear_s"], interval=1.0)
        (OUT / f"{sc['id']}_clear_samples.json").write_text(
            json.dumps(clear, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        hold_agg = aggregate(hold)
        clear_agg = aggregate(clear)
        judged = judge(sc, hold_agg, clear_agg)
        row = {
            "scenario": sc["id"],
            "label": sc["label"],
            "instruction": sc["instruction"],
            **judged,
            "at": datetime.now(timezone.utc).isoformat(),
        }
        results.append(row)
        (OUT / f"{sc['id']}_result.json").write_text(
            json.dumps(row, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        (OUT / "smoke_fisico_results_partial.json").write_text(
            json.dumps({"results": results}, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print("RESULTADO:", judged["result"], judged.get("notes"))
        time.sleep(3)

    live2 = get_json("/api/v1/live/status")
    sid2 = (live2.get("session") or {}).get("session_id")
    report = {
        "env": env,
        "session_preserved": sid2 == env.get("session_id"),
        "session_before": env.get("session_id"),
        "session_after_scenarios": sid2,
        "results": results,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    (OUT / "smoke_fisico_results.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps({"session_preserved": report["session_preserved"], "n": len(results)}, indent=2))


if __name__ == "__main__":
    import sys

    only = None
    if len(sys.argv) > 1:
        only = sys.argv[1].split(",")
    main(only=only)
