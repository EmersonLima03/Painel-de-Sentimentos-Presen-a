"""Teste guiado por voz do /debug/vision (solo e multi-pessoa).

- Voz: Windows SAPI (pt-BR), offline.
- Fonte de dados: GET /api/v1/live/debug-snapshot (so leitura).
- Privacidade: NAO grava imagens, nomes, student_id nem embeddings. Pessoas
  aparecem so como P1, P2... (ordem esquerda -> direita na imagem).
- Dependencias: apenas biblioteca padrao.

Uso:
  python rodar_teste_guiado.py --check                 # 1 amostra, valida a leitura
  python rodar_teste_guiado.py --teste-voz             # fala uma frase
  python rodar_teste_guiado.py --fase solo --sem-voz --escala 0.15   # ensaio rapido
  python rodar_teste_guiado.py --fase solo             # teste real, 1 pessoa
  python rodar_teste_guiado.py --fase multi            # teste real, >= 2 pessoas
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

URL = "http://127.0.0.1:8000/api/v1/live/debug-snapshot"
PASTA = Path(__file__).resolve().parent
INTERVALO_S = 0.25
LATENCIA_MAX_S = 3.0       # criterio: reagir em ate 3 s
SUSTENTACAO_MIN = 0.80     # criterio: estado mantido >= 80% da janela
NEUTROS = {"predominantly_neutral", "inconclusive", None}
SEM_OCLUSAO = {"none", None}
MAOS_LONGE = {"not_near_face", None}


# ----------------------------------------------------------------- voz (SAPI)
_PS = (
    "Add-Type -AssemblyName System.Speech;"
    "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
    "try{$s.SelectVoiceByHints([System.Speech.Synthesis.VoiceGender]::NotSet,"
    "[System.Speech.Synthesis.VoiceAge]::NotSet,0,"
    "[System.Globalization.CultureInfo]::GetCultureInfo('pt-BR'))}catch{};"
    "$s.Rate=0;$s.Speak($env:TESTE_TEXTO)"
)


def falar(texto: str, ativo: bool = True) -> None:
    print(f"  >>> {texto}", flush=True)
    if not ativo:
        return
    env = os.environ.copy()
    env["TESTE_TEXTO"] = texto
    subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", _PS],
        env=env, capture_output=True, check=False,
    )


# --------------------------------------------------------- leitura do snapshot
def extrair(tr: dict) -> dict:
    """Reduz uma track aos campos de interesse. Nunca copia identidade."""
    ff = tr.get("facial_features") or {}
    obs = tr.get("observability") or {}
    bbox = tr.get("person_bbox") or tr.get("bbox") or [None] * 4
    return {
        "ausente": False,
        "face_visivel": bool(obs.get("face_observable")),
        "abertura_olhos": ff.get("average_eye_openness"),
        "sorriso": ff.get("smile_score"),
        "expressao": (tr.get("expression") or {}).get("smoothed_state"),
        "cabeca": (tr.get("head_state") or {}).get("state"),
        "maos": (tr.get("hands") or {}).get("state"),
        "oclusao": (tr.get("face_occlusion") or {}).get("state"),
        "celular": (tr.get("phone") or {}).get("state"),
        "sonolencia": (tr.get("drowsiness") or {}).get("state"),
        "atencao": (tr.get("visual_attention") or {}).get("state"),
        "qualidade": (tr.get("observation_quality") or {}).get("overall_observability"),
        "nitidez": (tr.get("observation_quality") or {}).get("sharpness_score"),
        "pose_vis": (tr.get("observation_quality") or {}).get("pose_visibility"),
        "expr_conf": (tr.get("expression") or {}).get("confidence"),
        "expr_n": (tr.get("expression") or {}).get("sample_count"),
        "_track": tr.get("person_track_id"),
        "_x": (bbox[0] + bbox[2]) / 2 if bbox and bbox[0] is not None else None,
    }


AUSENTE = {
    "ausente": True, "face_visivel": False, "abertura_olhos": None, "sorriso": None,
    "expressao": None, "cabeca": None, "maos": None, "oclusao": None, "celular": None,
    "sonolencia": None, "atencao": None, "qualidade": None, "nitidez": None,
    "pose_vis": None, "expr_conf": None, "expr_n": None, "_track": None, "_x": None,
}


class Mapa:
    """Associa track ids a P1, P2... de forma estavel ao longo do teste."""

    def __init__(self) -> None:
        self.por_track: dict[str, str] = {}
        self.ultima_x: dict[str, float] = {}
        self.eventos: list[dict] = []

    def atribuir(self, t: float, tracks: list[dict]) -> dict[str, dict]:
        pessoas: dict[str, dict] = {}
        novos = []
        for s in tracks:
            p = self.por_track.get(s["_track"])
            if p and p not in pessoas:
                pessoas[p] = s
            else:
                novos.append(s)
        for s in sorted(novos, key=lambda d: d["_x"] if d["_x"] is not None else 0):
            livres = [p for p in self.ultima_x if p not in pessoas]
            if livres and s["_x"] is not None:
                p = min(livres, key=lambda q: abs(self.ultima_x[q] - s["_x"]))
                self.eventos.append({"t": t, "evento": "id_reassociado", "pessoa": p})
            else:
                p = f"P{len(self.ultima_x) + 1}"
                self.eventos.append({"t": t, "evento": "pessoa_nova", "pessoa": p})
            self.por_track[s["_track"]] = p
            pessoas[p] = s
        for p, s in pessoas.items():
            if s["_x"] is not None:
                self.ultima_x[p] = s["_x"]
        return pessoas


class Amostrador(threading.Thread):
    def __init__(self) -> None:
        super().__init__(daemon=True)
        self.parar = threading.Event()
        self.amostras: list[tuple[float, dict[str, dict]]] = []
        self.erros = 0
        self.mapa = Mapa()
        self.n_tracks_max = 0

    def run(self) -> None:
        while not self.parar.is_set():
            t0 = time.time()
            try:
                with urllib.request.urlopen(URL, timeout=3) as r:
                    snap = json.load(r)
                tracks = [extrair(tr) for tr in snap.get("tracks", [])]
                tracks.sort(key=lambda d: d["_x"] if d["_x"] is not None else 0)
                self.n_tracks_max = max(self.n_tracks_max, len(tracks))
                self.amostras.append((t0, self.mapa.atribuir(t0, tracks)))
            except Exception:
                self.erros += 1
            self.parar.wait(max(0.0, INTERVALO_S - (time.time() - t0)))


# ------------------------------------------------------------------ predicados
def p_neutro(s, b):
    return s["face_visivel"] and s["oclusao"] in SEM_OCLUSAO and s["expressao"] in NEUTROS


def p_mao(s, b):
    return (not s["ausente"]) and (s["maos"] not in MAOS_LONGE or s["oclusao"] not in SEM_OCLUSAO)


def p_rosto_coberto(s, b):
    return s["ausente"] or s["oclusao"] not in SEM_OCLUSAO or not s["face_visivel"]


def p_maos_fora(s, b):
    return s["face_visivel"] and s["maos"] in MAOS_LONGE and s["oclusao"] in SEM_OCLUSAO


def _base(b, p):
    return (b or {}).get(p) or 0.10


def p_olhos_fechados(s, b, p="P1"):
    a = s["abertura_olhos"]
    return (a is not None and a < 0.6 * _base(b, p)) or s["sonolencia"] not in ("none", "inconclusive", None)


def p_olhos_abertos(s, b, p="P1"):
    a = s["abertura_olhos"]
    return a is not None and a >= 0.8 * _base(b, p)


def p_sorriso(s, b):
    return s["expressao"] == "predominantly_positive" or (s["sorriso"] or 0) >= 0.5


def p_sem_sorriso(s, b):
    return s["expressao"] in NEUTROS and (s["sorriso"] or 0) < 0.5


def p_celular(s, b):
    return s["celular"] not in ("not_detected", None)


def p_celular_guardado(s, b):
    return s["celular"] in ("not_detected", None)


def p_cabeca_baixa(s, b):
    return "down" in (s["cabeca"] or "")


def p_cabeca_frente(s, b):
    return s["cabeca"] == "head_forward"


def p_ausente(s, b):
    return s["ausente"]


def _por_pessoa(f):
    """Adapta predicados que precisam saber a pessoa (linha de base de olhos)."""
    def fabricar(p):
        return lambda s, b: f(s, b, p)
    return fabricar


FECHADOS, ABERTOS = _por_pessoa(p_olhos_fechados), _por_pessoa(p_olhos_abertos)

# id, fala, mantem_s, {pessoa: predicado}, calibra_olhos
SOLO = [
    ("S0", "Olhe para a câmera, com a cara normal.", 8, {"P1": p_neutro}, True),
    ("S1", "Ponha uma mão no rosto.", 8, {"P1": p_mao}, False),
    ("S2", "Agora duas mãos no rosto.", 8, {"P1": p_rosto_coberto}, False),
    ("S3", "Tire as mãos do rosto.", 6, {"P1": p_maos_fora}, False),
    ("S4", "Feche os olhos e continue com eles fechados.", 8, {"P1": FECHADOS("P1")}, False),
    ("S5", "Abra os olhos.", 6, {"P1": ABERTOS("P1")}, False),
    ("S6", "Sorria.", 8, {"P1": p_sorriso}, False),
    ("S7", "Volte ao normal, sem sorrir.", 6, {"P1": p_sem_sorriso}, False),
    ("S8", "Pegue o celular na mão e mexa nele.", 8, {"P1": p_celular}, False),
    ("S8b", "Guarde o celular, fora do quadro.", 6, {"P1": p_celular_guardado}, False),
    ("S9", "Fique de cabeça baixa.", 8, {"P1": p_cabeca_baixa}, False),
    ("S10", "Levante a cabeça e olhe para a câmera.", 6, {"P1": p_cabeca_frente}, False),
]

# Fase de estabilidade: mede oscilacao de estados com a pessoa parada.
ESTAB = [
    ("E0", "Fique parado, olhando para a câmera, sem mexer e sem falar, por um minuto.", 60,
     {"P1": p_neutro}, False),
]

MULTI = [
    ("M0", "Todos olhem para a câmera, com a cara normal.", 8,
     {"P1": p_neutro, "P2": p_neutro}, True),
    ("M1", "Pessoa da esquerda, ponha uma mão no rosto. Pessoa da direita, fique normal.", 8,
     {"P1": p_mao, "P2": p_neutro}, False),
    ("M2", "Pessoa da esquerda, tire a mão e feche os olhos. Pessoa da direita, sorria.", 8,
     {"P1": FECHADOS("P1"), "P2": p_sorriso}, False),
    ("M3", "Pessoa da esquerda, saia do quadro por cinco segundos. Pessoa da direita, fique normal.", 6,
     {"P1": p_ausente, "P2": p_neutro}, False),
    ("M3b", "Pessoa da esquerda, volte para o seu lugar. Pessoa da direita, continue normal.", 8,
     {"P1": p_neutro, "P2": p_neutro}, False),
    ("M4", "Todos de cabeça baixa.", 8,
     {"P1": p_cabeca_baixa, "P2": p_cabeca_baixa}, False),
    ("M5", "Todos levantem a cabeça.", 6,
     {"P1": p_cabeca_frente, "P2": p_cabeca_frente}, False),
]

CAMPOS = ["ausente", "face_visivel", "abertura_olhos", "sorriso", "expressao", "cabeca",
          "maos", "oclusao", "celular", "sonolencia", "atencao",
          "qualidade", "nitidez", "pose_vis", "expr_conf", "expr_n"]


# ------------------------------------------------------------------ avaliacao
def avaliar(amostras, janelas, roteiro, base):
    resumo = []
    for (cid, fala, hold, alvos, _), (t_ini, t_fim) in zip(roteiro, janelas):
        for pessoa, pred in alvos.items():
            serie = [(t, ps.get(pessoa, AUSENTE)) for t, ps in amostras if t_ini <= t <= t_fim]
            oks = [(t, bool(pred(s, base))) for t, s in serie]
            primeiro = next((t for t, ok in oks if ok), None)
            janela = [ok for t, ok in oks if t >= t_ini + LATENCIA_MAX_S]
            sust = (sum(janela) / len(janela)) if janela else None
            reacao = (primeiro - t_ini) if primeiro is not None else None
            if len(oks) < 8 or sust is None:
                veredito = "SEM_DADOS"
            elif reacao is not None and reacao <= LATENCIA_MAX_S and sust >= SUSTENTACAO_MIN:
                veredito = "APROVADO"
            else:
                veredito = "REPROVADO"
            resumo.append({
                "cenario": cid, "pessoa": pessoa, "fala": fala,
                "reacao_s": None if reacao is None else round(reacao, 2),
                "sustentacao_pct": None if sust is None else round(100 * sust, 1),
                "amostras": len(oks), "veredito": veredito,
            })
    return resumo


def gravar(amostras, janelas, roteiro, resumo, fase, amostrador, base, escala):
    pasta = PASTA / "resultados"
    pasta.mkdir(exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    t0 = amostras[0][0] if amostras else 0
    with open(pasta / f"{marca}_{fase}.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t_s", "cenario", "pessoa"] + CAMPOS + ["esperado_ok"])
        for t, ps in amostras:
            cen = next((c[0] for c, (a, b) in zip(roteiro, janelas) if a <= t <= b), "")
            alvos = next((c[3] for c, (a, b) in zip(roteiro, janelas) if a <= t <= b), {})
            for p in sorted(set(ps) | set(alvos)):
                s = ps.get(p, AUSENTE)
                ok = bool(alvos[p](s, base)) if p in alvos else ""
                w.writerow([round(t - t0, 2), cen, p] + [s[c] for c in CAMPOS] + [ok])
    meta = {
        "fase": fase, "escala_tempo": escala, "intervalo_s": INTERVALO_S,
        "criterios": {"latencia_max_s": LATENCIA_MAX_S, "sustentacao_min": SUSTENTACAO_MIN},
        "linha_base_abertura_olhos": base, "erros_leitura": amostrador.erros,
        "pessoas_max_simultaneas": amostrador.n_tracks_max,
        "eventos_identidade": amostrador.mapa.eventos, "resumo": resumo,
    }
    (pasta / f"{marca}_{fase}.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return pasta / f"{marca}_{fase}.csv"


# ---------------------------------------------------------------------- main
def checar() -> int:
    try:
        with urllib.request.urlopen(URL, timeout=5) as r:
            snap = json.load(r)
    except Exception as e:
        print(f"ERRO: nao consegui ler {URL}: {e}")
        return 1
    tracks = sorted((extrair(t) for t in snap.get("tracks", [])), key=lambda d: d["_x"] or 0)
    print(f"{len(tracks)} pessoa(s) no quadro")
    for i, s in enumerate(tracks, 1):
        print(f"P{i}:", {k: v for k, v in s.items() if not k.startswith("_")})
    return 0 if tracks else 2


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fase", choices=["solo", "multi", "estab"])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--teste-voz", action="store_true")
    ap.add_argument("--sem-voz", action="store_true")
    ap.add_argument("--escala", type=float, default=1.0, help="multiplica os tempos (ensaio)")
    ap.add_argument("--so", default="", help="repete so estes cenarios, ex.: S3,S8b,S9")
    a = ap.parse_args()

    if a.check:
        return checar()
    if a.teste_voz:
        falar("Teste de voz. Se você está me ouvindo, o guia está funcionando.")
        return 0
    if not a.fase:
        ap.error("informe --fase solo|multi (ou --check / --teste-voz)")

    roteiro = {"solo": SOLO, "multi": MULTI, "estab": ESTAB}[a.fase]
    if a.so:
        pedidos = {x.strip() for x in a.so.split(",") if x.strip()}
        roteiro = [c for c in roteiro if c[0] in pedidos]
        if not roteiro:
            ap.error(f"nenhum cenario encontrado para --so {a.so}")
    minimo = 2 if a.fase == "multi" else 1
    voz = not a.sem_voz

    am = Amostrador()
    am.start()
    time.sleep(1.5)
    if not am.amostras or max(len(ps) for _, ps in am.amostras) < minimo:
        am.parar.set()
        print(f"ABORTADO: preciso de pelo menos {minimo} pessoa(s) visivel(is) na camera "
              f"(vistas: {am.n_tracks_max}; erros de leitura: {am.erros}).")
        return 2

    falar(f"Teste guiado começando em {int(8 * a.escala) or 1} segundos. Posicione-se de frente para a câmera.", voz)
    time.sleep(8 * a.escala)

    # Fixa P1, P2... (esquerda -> direita) so agora, com todos ja no quadro.
    ultimo = am.amostras[-1][1] if am.amostras else {}
    if len(ultimo) < minimo:
        am.parar.set()
        print(f"ABORTADO: no inicio do roteiro havia {len(ultimo)} pessoa(s); preciso de {minimo}.")
        return 2
    am.mapa = Mapa()
    am.amostras = []
    time.sleep(INTERVALO_S * 3)

    janelas: list[tuple[float, float]] = []
    base: dict[str, float] = {}
    for cid, fala, hold, alvos, calibra in roteiro:
        print(f"\n[{cid}]", flush=True)
        falar(fala, voz)
        t_ini = time.time()          # reacao medida a partir do fim da fala
        time.sleep(hold * a.escala)
        t_fim = time.time()
        janelas.append((t_ini, t_fim))
        if calibra:
            for p in alvos:
                vals = [ps[p]["abertura_olhos"] for t, ps in am.amostras
                        if t_ini <= t <= t_fim and p in ps and ps[p]["abertura_olhos"] is not None]
                if vals:
                    base[p] = round(statistics.median(vals), 4)
            print(f"  linha de base de abertura dos olhos: {base}", flush=True)
        time.sleep(2 * a.escala)

    falar("Teste concluído. Obrigado.", voz)
    am.parar.set()
    am.join(timeout=3)

    resumo = avaliar(am.amostras, janelas, roteiro, base)
    arq = gravar(am.amostras, janelas, roteiro, resumo, a.fase, am, base, a.escala)

    print("\n=== RESULTADO ===")
    for r in resumo:
        print(f"{r['cenario']:4} {r['pessoa']:3} {r['veredito']:10} "
              f"reacao={r['reacao_s']}s sustentacao={r['sustentacao_pct']}% n={r['amostras']}")
    print(f"\nLog: {arq}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
