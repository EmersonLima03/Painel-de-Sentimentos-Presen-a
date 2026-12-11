"""Teste guiado EX+/EX= com coaching ao vivo no terminal."""
from __future__ import annotations

import json
import sys
import time

import httpx

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "http://127.0.0.1:8000/api/v1/live/debug-snapshot"
PHASES = [
    # (start_s, end_s, expected_key, instruction)
    (0, 15, "neutral", "CARA SERIA — boca fechada, SEM sorrir"),
    (15, 35, "positive", "SORRIA AGORA COM DENTES — boca aberta, MANTENHA ate eu pedir para parar"),
    (35, 50, "neutral", "PARE DE SORRIR — volte à cara séria / neutra"),
]


def banner(msg: str) -> None:
    print()
    print("=" * 64)
    print(msg)
    print("=" * 64)
    print(flush=True)


def expected_ok(smooth: str | None, want: str) -> bool:
    if want == "neutral":
        return smooth in ("predominantly_neutral", "inconclusive", None)
    if want == "positive":
        return smooth == "predominantly_positive"
    return False


def main() -> None:
    banner("PREPARE-SE")
    print("1) Abra este TERMINAL e deixe visivel", flush=True)
    print("2) Abra http://127.0.0.1:8000/debug/vision", flush=True)
    print("3) Fique na frente da camera", flush=True)
    print("Countdown 8s — use para se posicionar:", flush=True)
    for n in range(8, 0, -1):
        print(f"  ... {n}", flush=True)
        time.sleep(1)

    banner("COMEÇOU — siga só o que aparecer em >>>")
    t0 = time.time()
    prev_phase = None
    prev_row = None
    last_tick_print = -1.0
    transitions: list[dict] = []
    last_smooth = None
    rows: list[dict] = []
    total = PHASES[-1][1]

    while True:
        elapsed = time.time() - t0
        if elapsed >= total:
            break

        phase = None
        for a, b, want, instr in PHASES:
            if a <= elapsed < b:
                phase = (a, b, want, instr)
                break

        if phase and phase[0] != prev_phase:
            a, b, want, instr = phase
            banner(f">>> AGORA ({a:.0f}–{b:.0f}s): {instr}")
            print(f"Esperado no card: {'NEUTRO' if want == 'neutral' else 'POSITIVO'}", flush=True)
            prev_phase = phase[0]

        # countdown remaining in phase every 5s
        if phase and elapsed - last_tick_print >= 5.0:
            a, b, want, instr = phase
            left = max(0, int(b - elapsed))
            print(f"  [{elapsed:4.0f}s] ainda nesta fase por ~{left}s — {instr[:40]}...", flush=True)
            last_tick_print = elapsed

        try:
            d = httpx.get(URL, timeout=10).json()
        except Exception as e:
            print(f"  [{elapsed:5.1f}s] ERRO API: {e}", flush=True)
            time.sleep(0.5)
            continue

        tracks = d.get("tracks") or []
        if not tracks:
            row = {"t": round(elapsed, 1), "tracks": 0}
        else:
            tr = tracks[0]
            ex = tr.get("expression") or {}
            ff = tr.get("facial_features") or {}
            smooth = ex.get("smoothed_state")
            want = phase[2] if phase else "?"
            ok = expected_ok(smooth, want) if phase else False
            row = {
                "t": round(elapsed, 1),
                "sensor": smooth,
                "match": "OK" if ok else "DIFERE",
                "boost": ex.get("smile_boost"),
                "lm": ff.get("smile_score"),
                "mouth": ff.get("mouth_open_score"),
                "raw": ex.get("raw_label"),
            }
            if last_smooth is not None and smooth != last_smooth:
                transitions.append(
                    {
                        "t": row["t"],
                        "from": last_smooth,
                        "to": smooth,
                        "boost": row["boost"],
                        "lm": row["lm"],
                        "mouth": row["mouth"],
                    }
                )
            last_smooth = smooth

        if row != prev_row:
            print(json.dumps(row, ensure_ascii=True), flush=True)
            rows.append(row)
            prev_row = row

        time.sleep(0.35)

    banner("FIM DO TESTE")
    print("Transições:")
    for tr in transitions:
        print(json.dumps(tr, ensure_ascii=True))

    def slice_rows(a: float, b: float) -> list[dict]:
        return [r for r in rows if isinstance(r.get("t"), (int, float)) and a <= r["t"] < b]

    for a, b, want, instr in PHASES:
        chunk = slice_rows(a, b)
        if want == "neutral":
            bad = sum(1 for r in chunk if r.get("sensor") == "predominantly_positive")
            print(f"Fase {a:.0f}-{b:.0f}s (sério): frames={len(chunk)} positivos_indesejados={bad}")
        else:
            good = sum(1 for r in chunk if r.get("sensor") == "predominantly_positive")
            first = next((r["t"] for r in chunk if r.get("sensor") == "predominantly_positive"), None)
            print(
                f"Fase {a:.0f}-{b:.0f}s (sorriso): frames={len(chunk)} positivos={good} "
                f"primeira_positiva={first}"
            )


if __name__ == "__main__":
    main()
