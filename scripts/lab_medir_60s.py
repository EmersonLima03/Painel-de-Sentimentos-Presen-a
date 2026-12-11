"""Mede 60 s do /api/v1/live/debug-snapshot e imprime um resumo (so contagens).

Uso (servidor ja no ar, pessoa de frente para a camera):
    python scripts/lab_medir_60s.py                 # 60 s, http://127.0.0.1:8000
    python scripts/lab_medir_60s.py --seg 30 --porta 8001

Privacidade (LGPD): nao imprime nome, student_id, imagem nem embedding; so se houve
identificacao ("identificado") e a confianca. Documentacao:
docs/testes/teste_guiado/LAB_CAMERA_INTELBRAS.md
"""
from __future__ import annotations

import argparse
import collections
import json
import time
import urllib.request


def media(xs):
    return round(sum(xs) / len(xs), 2) if xs else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seg", type=int, default=60)
    ap.add_argument("--porta", type=int, default=8000)
    args = ap.parse_args()
    url = f"http://127.0.0.1:{args.porta}/api/v1/live/debug-snapshot"

    n = rosto = desc = identificado = 0
    idade, analytics, yolo, fsize, idconf, pessoas = [], [], [], [], [], []
    expr, sono = collections.Counter(), collections.Counter()
    quadro = None
    t0 = time.time()
    while time.time() - t0 < args.seg:
        try:
            d = json.load(urllib.request.urlopen(url, timeout=6))
        except Exception:
            desc += 1
            time.sleep(1)
            continue
        n += 1
        idade.append(time.time() - d["updated_at"])
        if not d.get("camera_signal", {}).get("is_connected"):
            desc += 1
        lat = d.get("latencies_ms", {})
        if lat.get("total_analytics"):
            analytics.append(lat["total_analytics"])
        pd = d.get("classroom_counts", {}).get("person_detector", {})
        if pd.get("inference_ms"):
            yolo.append(pd["inference_ms"])
            quadro = (pd.get("frame_width"), pd.get("frame_height"))
        trs = d.get("tracks", [])
        pessoas.append(len(trs))
        melhor = None
        for t in trs:
            s = (t.get("observation_quality") or {}).get("face_size_score") or 0
            if melhor is None or s > melhor[0]:
                melhor = (s, t)
        if melhor and melhor[0] > 0:
            rosto += 1
            t = melhor[1]
            fsize.append(melhor[0])
            if t.get("full_name"):
                identificado += 1
                idconf.append(t.get("identity_confidence") or 0)
            expr[str((t.get("expression") or {}).get("normalized_state"))] += 1
            sono[str((t.get("drowsiness") or {}).get("state"))] += 1
        time.sleep(1)

    print(f"quadro={quadro} amostras={n} desconectado={desc}")
    print(f"idade do dado: media {media(idade)} s, max {round(max(idade), 1) if idade else None} s")
    print(f"analytics {media(analytics)} ms | detector de pessoa {media(yolo)} ms | pessoas (media) {media(pessoas)}")
    print(f"ROSTO observado: {rosto}/{n} ({100 * rosto // max(n, 1)}%) | face_size medio {media(fsize)}")
    print(f"identificado: {identificado}/{n} | confianca media {media(idconf)}")
    print("expressao:", dict(expr))
    print("sonolencia:", dict(sono))
    if n and rosto == 0:
        print("\nATENCAO: rosto 0%. Confira no log do servidor se aparece 'using_simulation_detector'"
              " (faltou SIMULATION=0 REAL=1) e se ha alguem de frente para a camera.")


if __name__ == "__main__":
    main()
