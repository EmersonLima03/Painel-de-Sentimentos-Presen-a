"""Mede custo por etapa (ms) e CPU do servidor com 1 pessoa e projeta N pessoas.
Le apenas latencias do /api/v1/live/debug-snapshot (nada biometrico).
Uso: python medir_carga.py [--seg 60] [--url http://127.0.0.1:8000] [--pessoas 1,2,3,5,10]
"""
import argparse, json, statistics as st, subprocess, time, urllib.request

def pct(v, p):
    v = sorted(v); return v[min(len(v)-1, int(p/100*len(v)))] if v else None

def cpu_servidor():
    cmd = ("(Get-CimInstance Win32_PerfFormattedData_PerfProc_Process | Where-Object {$_.Name -like 'python*'} "
           "| Measure-Object PercentProcessorTime -Sum).Sum")
    try:
        o = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=10).stdout.strip()
        return float(o) if o else None
    except Exception:
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seg", type=int, default=60); ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--pessoas", default="1,2,3,5,10"); a = ap.parse_args()
    campos = {}; cpus = []; n_tracks = []; t0 = time.time()
    while time.time() - t0 < a.seg:
        try:
            d = json.load(urllib.request.urlopen(a.url + "/api/v1/live/debug-snapshot", timeout=5))
        except Exception:
            time.sleep(0.5); continue
        tr = d.get("tracks") or []; n_tracks.append(len(tr))
        for t in tr:
            for k, v in (t.get("latencies_ms") or {}).items():
                if isinstance(v, (int, float)): campos.setdefault(k, []).append(v)
            for k in ("phone_detector", "person_detector"):
                v = (t.get(k) or {}).get("inference_ms")
                if isinstance(v, (int, float)): campos.setdefault(k, []).append(v)
        c = cpu_servidor()
        if c is not None: cpus.append(c)
        time.sleep(1.0)
    print(f"amostras de tracks: {len(n_tracks)} | pessoas medias: {st.mean(n_tracks) if n_tracks else 0:.1f}")
    print(f"{'etapa':28} {'mediana':>9} {'p95':>9}")
    for k, v in sorted(campos.items()):
        print(f"{k:28} {st.median(v):9.1f} {pct(v,95):9.1f}")
    if cpus: print(f"CPU python (soma, % de 1 nucleo; 800=8 threads): mediana {st.median(cpus):.0f} p95 {pct(cpus,95):.0f}")
    base = st.median(campos.get("total_analytics", [0]))
    print("\nProjecao (analise por pessoa serial, 1 cadencia de analise/s):")
    for n in [int(x) for x in a.pessoas.split(",")]:
        ms = base * n
        print(f"  {n:2d} pessoas: ~{ms:6.0f} ms de analise por ciclo -> {'OK' if ms < 700 else 'RISCO' if ms < 1000 else 'ESTOURA 1 s'}")

main()
