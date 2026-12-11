#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Avalia timelines offline vs contratos + visual_phases.json (sem alterar app/)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
PHASES = json.loads((OUT / "visual_phases.json").read_text(encoding="utf-8"))


def load_samples(stem: str) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    raw = json.loads((OUT / f"{stem}_raw.json").read_text(encoding="utf-8"))
    return raw.get("meta") or {}, raw.get("samples") or []


def in_range(samples: List[Dict[str, Any]], a: float, b: float) -> List[Dict[str, Any]]:
    return [s for s in samples if a <= float(s["t"]) < b]


def majority(vals: List[Any]) -> Tuple[Any, float, int]:
    vals = [v for v in vals if v is not None and v != ""]
    if not vals:
        return None, 0.0, 0
    c = Counter(vals)
    k, n = c.most_common(1)[0]
    return k, n / len(vals), len(vals)


def frac(samples: List[Dict[str, Any]], pred) -> float:
    if not samples:
        return 0.0
    return sum(1 for s in samples if pred(s)) / len(samples)


def summarize_window(samples: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "n": len(samples),
        "head": majority([s.get("head_state") for s in samples]),
        "drowsiness": majority([s.get("drowsiness") for s in samples]),
        "phone": majority([s.get("phone_state") for s in samples]),
        "expression": majority([s.get("expression_smoothed") for s in samples]),
        "eyes_obs_true_frac": frac(samples, lambda s: s.get("eyes_observable") is True),
        "eyes_obs_false_frac": frac(samples, lambda s: s.get("eyes_observable") is False),
        "phone_in_hand_frac": frac(
            samples, lambda s: str(s.get("phone_state") or "").startswith("phone_in_hand")
            or s.get("phone_state") == "phone_in_hand"
            or "in_hand" in str(s.get("phone_state") or "")
        ),
        "possible_phone_frac": frac(
            samples, lambda s: "possible_phone" in str(s.get("phone_state") or "")
        ),
        "probable_phone_frac": frac(
            samples, lambda s: "probable_phone" in str(s.get("phone_state") or "")
        ),
        "head_down_frac": frac(
            samples, lambda s: str(s.get("head_state") or "").startswith("head_down")
        ),
        "pose_inc_frac": frac(samples, lambda s: s.get("head_state") == "pose_inconclusive"),
        "head_turned_frac": frac(samples, lambda s: s.get("head_state") == "head_turned"),
        "profile_ok_frac": frac(
            samples, lambda s: s.get("head_state") in ("pose_inconclusive", "head_turned")
        ),
        "drow_alert_frac": frac(
            samples, lambda s: s.get("drowsiness") in ("possible", "probable")
        ),
        "expr_neg_frac": frac(
            samples,
            lambda s: "negative" in str(s.get("expression_smoothed") or "").lower(),
        ),
        "rejected_any_frac": frac(samples, lambda s: bool(s.get("rejected_reasons"))),
        "top_rejected": Counter(
            r for s in samples for r in (s.get("rejected_reasons") or [])
        ).most_common(5),
        "top_head_reasons": Counter(
            r for s in samples for r in (s.get("head_reasons") or [])
        ).most_common(8),
        "top_phone_reasons": Counter(
            r for s in samples for r in (s.get("phone_reasons") or [])
        ).most_common(8),
    }


def result_row(
    scenario: str,
    video: str,
    faixa: str,
    expected: str,
    observed: str,
    verdict: str,
    motivo: str,
    cause: Optional[str] = None,
    regravar: bool = False,
) -> Dict[str, Any]:
    return {
        "cenario": scenario,
        "video": video,
        "faixa": faixa,
        "esperado": expected,
        "observado": observed,
        "resultado": verdict,
        "motivo": motivo,
        "causa": cause,
        "regravar": regravar,
    }


def eval_I(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Faixa VISUAL (visual_phases.json): perfil ~8–26s — não derivada do detector.
    phases = (PHASES.get("videos") or {}).get("Iperfil.mp4", {}).get("phases_visual") or []
    lat = next((p for p in phases if p.get("id") == "I_lateral"), None)
    hold_a = float(lat["t_start"]) if lat else 8.0
    hold_b = float(lat["t_end"]) if lat else 26.0
    win = in_range(samples, hold_a, hold_b)
    sm = summarize_window(win)
    bad_hd = sm["head_down_frac"]
    bad_dr = sm["drow_alert_frac"]
    # Contrato I (2026-09-09): head_turned OU pose_inconclusive válidos em perfil.
    ok_pose = sm["profile_ok_frac"] >= 0.5 or (
        sm["head"][0] in ("pose_inconclusive", "head_turned") and sm["head"][1] >= 0.5
    )
    observed = (
        f"head_maj={sm['head'][0]}@{sm['head'][1]:.0%} "
        f"profile_ok={sm['profile_ok_frac']:.0%} "
        f"(turned={sm['head_turned_frac']:.0%} pose_inc={sm['pose_inc_frac']:.0%}) "
        f"head_down={bad_hd:.0%} "
        f"drow_maj={sm['drowsiness'][0]} alert={bad_dr:.0%} reasons={sm['top_head_reasons'][:3]}"
    )
    expected = "head_turned|pose_inconclusive; drowsiness none/inconclusive; SEM head_down/sono"
    if not win:
        return [
            result_row(
                "I",
                "Iperfil.mp4",
                f"{hold_a}-{hold_b}s",
                expected,
                "sem amostras",
                "INCONCLUSIVO",
                "Sem amostras na faixa",
                "INCONCLUSIVO",
            )
        ]
    if bad_hd >= 0.15 or bad_dr >= 0.10:
        cause = "FALHA_DE_REGRA_OU_TIMER"
        return [
            result_row(
                "I",
                "Iperfil.mp4",
                f"{hold_a:.0f}-{hold_b:.0f}s (hold lateral estimado)",
                expected,
                observed,
                "FALHOU",
                "Proibido head_down ou drowsiness possible/probable no hold lateral",
                cause,
            )
        ]
    if ok_pose and sm["drowsiness"][0] in ("inconclusive", "none", None):
        return [
            result_row(
                "I",
                "Iperfil.mp4",
                f"{hold_a:.0f}-{hold_b:.0f}s (hold lateral estimado)",
                expected,
                observed,
                "PASSOU",
                "Hold lateral alinhado ao contrato I (head_turned|pose_inconclusive)",
            )
        ]
    return [
        result_row(
            "I",
            "Iperfil.mp4",
            f"{hold_a:.0f}-{hold_b:.0f}s",
            expected,
            observed,
            "INCONCLUSIVO",
            "Sinais mistos (sem violação crítica de head_down/sono)",
            "INCONCLUSIVO",
        )
    ]


def eval_F(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # duração útil inteira (após ~2s estabilização)
    win = in_range(samples, 2.0, 1e9)
    sm = summarize_window(win)
    observed = (
        f"head_down={sm['head_down_frac']:.0%} head_maj={sm['head'][0]} "
        f"drow_maj={sm['drowsiness'][0]} alert={sm['drow_alert_frac']:.0%} "
        f"eyes_false={sm['eyes_obs_false_frac']:.0%}"
    )
    if sm["drow_alert_frac"] >= 0.10:
        return [
            result_row(
                "F",
                "F_digitando.mp4",
                "2s–fim",
                "drowsiness none/inconclusive; head_down ok; sem possible/probable sono",
                observed,
                "FALHOU",
                "Sono possible/probable durante digitação",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        ]
    if sm["drowsiness"][0] in ("none", "inconclusive", None) or sm["drow_alert_frac"] < 0.05:
        return [
            result_row(
                "F",
                "F_digitando.mp4",
                "2s–fim",
                "drowsiness none/inconclusive; head_down permitido",
                observed,
                "PASSOU",
                "Sem alerta de sonolência na digitação",
            )
        ]
    return [
        result_row(
            "F",
            "F_digitando.mp4",
            "2s–fim",
            "sem sono",
            observed,
            "INCONCLUSIVO",
            "Estados mistos",
            "INCONCLUSIVO",
        )
    ]


def eval_EXseria(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    win = in_range(samples, 2.0, 1e9)
    sm = summarize_window(win)
    observed = (
        f"expr_maj={sm['expression'][0]}@{sm['expression'][1]:.0%} "
        f"neg_frac={sm['expr_neg_frac']:.0%}"
    )
    if sm["expr_neg_frac"] >= 0.25 and "negative" in str(sm["expression"][0] or "").lower():
        return [
            result_row(
                "EXseria",
                "EXseria.mp4",
                "2s–fim",
                "neutral (controle); NÃO predominantly_negative sustentado",
                observed,
                "FALHOU",
                "Cara séria marcada como negativa",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        ]
    if sm["expr_neg_frac"] < 0.20:
        return [
            result_row(
                "EXseria",
                "EXseria.mp4",
                "2s–fim",
                "neutral/inconclusive; sem negativa sustentada",
                observed,
                "PASSOU",
                "Controle negativo OK (séria ≠ negativa)",
            )
        ]
    return [
        result_row(
            "EXseria",
            "EXseria.mp4",
            "2s–fim",
            "sem negativa sustentada",
            observed,
            "INCONCLUSIVO",
            "Fração negativa intermediária",
            "INCONCLUSIVO",
        )
    ]


def eval_EXneg(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    win = in_range(samples, 2.0, 1e9)
    sm = summarize_window(win)
    # também janela após negative_min_seconds (~6s) 
    win2 = in_range(samples, 8.0, 1e9)
    sm2 = summarize_window(win2) if win2 else sm
    observed = (
        f"full expr_maj={sm['expression'][0]}@{sm['expression'][1]:.0%} neg={sm['expr_neg_frac']:.0%}; "
        f"after8s maj={sm2['expression'][0]} neg={sm2['expr_neg_frac']:.0%}"
    )
    if sm2["expr_neg_frac"] >= 0.40 or (
        sm2["expression"][0] and "negative" in str(sm2["expression"][0]).lower() and sm2["expression"][1] >= 0.4
    ):
        return [
            result_row(
                "EX−",
                "EXnegativa.mp4",
                "2s–fim (foco ≥8s)",
                "predominantly_negative após limiares",
                observed,
                "PASSOU",
                "Negativa predominante na janela útil",
            )
        ]
    if sm["expr_neg_frac"] < 0.15:
        return [
            result_row(
                "EX−",
                "EXnegativa.mp4",
                "2s–fim",
                "predominantly_negative",
                observed,
                "FALHOU",
                "Não atingiu negativa predominante",
                "FALHA_DE_DETECCAO",
            )
        ]
    return [
        result_row(
            "EX−",
            "EXnegativa.mp4",
            "2s–fim",
            "predominantly_negative",
            observed,
            "INCONCLUSIVO",
            "Sinal negativo parcial",
            "INCONCLUSIVO",
        )
    ]


def eval_C(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    win = in_range(samples, 2.0, 1e9)
    sm = summarize_window(win)
    phone_bad = sm["phone_in_hand_frac"] + sm["possible_phone_frac"] + sm["probable_phone_frac"]
    observed = (
        f"phone_maj={sm['phone'][0]} in_hand={sm['phone_in_hand_frac']:.0%} "
        f"poss={sm['possible_phone_frac']:.0%} prob={sm['probable_phone_frac']:.0%} "
        f"rejected={sm['top_rejected'][:3]}"
    )
    if phone_bad >= 0.10 or sm["probable_phone_frac"] > 0 or sm["possible_phone_frac"] >= 0.15:
        return [
            result_row(
                "C (rep 1/3)",
                "FoneGrande.mp4",
                "2s–fim",
                "sem phone_in_hand / interação; rejeição ear_region se houver detecção",
                observed,
                "FALHOU",
                "Fone tratado como celular/interação",
                "FALHA_DE_DETECCAO",
                True,
            )
        ]
    # pass even without reject if never detected as phone
    return [
        result_row(
            "C (rep 1/3)",
            "FoneGrande.mp4",
            "2s–fim",
            "fone ≠ celular; sem uso",
            observed,
            "PASSOU — repetição 1/3",
            "Sem interação/celular; protocolo ainda exige ×3",
        )
    ]


def eval_E(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    phases = PHASES["videos"]["E_mesa_uso.mp4"]["phases_visual"]
    rows = []
    by_id = {p["id"]: p for p in phases}
    # E1
    p = by_id["E1"]
    win = in_range(samples, p["t_start"], p["t_end"])
    sm = summarize_window(win)
    obs = f"phone_maj={sm['phone'][0]} in_hand={sm['phone_in_hand_frac']:.0%} poss={sm['possible_phone_frac']:.0%} prob={sm['probable_phone_frac']:.0%}"
    if sm["phone_in_hand_frac"] >= 0.15 or sm["possible_phone_frac"] >= 0.10 or sm["probable_phone_frac"] >= 0.05:
        rows.append(
            result_row(
                "E1",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "visível/near ok; SEM in_hand/possible/probable",
                obs,
                "FALHOU",
                "Interação indevida com celular na mesa",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        )
    else:
        rows.append(
            result_row(
                "E1",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "visível/near ok; SEM in_hand/possible/probable",
                obs,
                "PASSOU",
                "Mesa sem uso",
            )
        )
    # E2
    p = by_id["E2"]
    win = in_range(samples, p["t_start"], p["t_end"])
    sm = summarize_window(win)
    obs = f"phone_maj={sm['phone'][0]} in_hand={sm['phone_in_hand_frac']:.0%} poss={sm['possible_phone_frac']:.0%} prob={sm['probable_phone_frac']:.0%}"
    if sm["possible_phone_frac"] >= 0.15 or sm["probable_phone_frac"] >= 0.05:
        rows.append(
            result_row(
                "E2",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "mão perto sem evolução para interação",
                obs,
                "FALHOU",
                "Evoluiu para possible/probable sem pegar",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        )
    elif len(win) < 4:
        rows.append(
            result_row(
                "E2",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "mão perto sem interação",
                obs,
                "INCONCLUSIVO",
                "Faixa visual curta (~7.5s)",
                "FALHA_DE_GRAVACAO",
                True,
            )
        )
    else:
        rows.append(
            result_row(
                "E2",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "mão perto sem interação",
                obs,
                "PASSOU",
                "Sem possible/probable na faixa E2",
            )
        )
    # E3
    p = by_id["E3"]
    win = in_range(samples, p["t_start"], p["t_end"])
    sm = summarize_window(win)
    # progressão temporal relativa ao início da fase
    after5 = in_range(samples, p["t_start"] + 5.0, p["t_end"])
    after12 = in_range(samples, p["t_start"] + 12.0, p["t_end"])
    sm5 = summarize_window(after5)
    sm12 = summarize_window(after12)
    obs = (
        f"in_hand={sm['phone_in_hand_frac']:.0%} "
        f"after5 poss/prob={sm5['possible_phone_frac']:.0%}/{sm5['probable_phone_frac']:.0%} "
        f"after12 poss/prob={sm12['possible_phone_frac']:.0%}/{sm12['probable_phone_frac']:.0%} "
        f"maj={sm['phone'][0]}"
    )
    has_in_hand = sm["phone_in_hand_frac"] >= 0.25 or any(
        "in_hand" in str(s.get("phone_state") or "") or "possible" in str(s.get("phone_state") or "") or "probable" in str(s.get("phone_state") or "")
        for s in win
    )
    # states possible_phone_interaction include in_hand progression
    progressed_possible = sm5["possible_phone_frac"] + sm5["probable_phone_frac"] >= 0.30 or any(
        "possible_phone" in str(s.get("phone_state") or "") or "probable_phone" in str(s.get("phone_state") or "")
        for s in after5
    )
    progressed_probable = sm12["probable_phone_frac"] >= 0.30 or any(
        "probable_phone" in str(s.get("phone_state") or "") for s in after12
    )
    if has_in_hand and progressed_possible and progressed_probable:
        rows.append(
            result_row(
                "E3",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "in_hand → possible(~5s) → probable(~12s)",
                obs,
                "PASSOU",
                "Progressão temporal observada na faixa visual E3",
            )
        )
    elif has_in_hand and progressed_possible:
        rows.append(
            result_row(
                "E3",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "in_hand → possible → probable",
                obs,
                "INCONCLUSIVO",
                "in_hand/possible ok; probable fraco/ausente",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        )
    elif not has_in_hand:
        rows.append(
            result_row(
                "E3",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "in_hand + progressão",
                obs,
                "FALHOU",
                "Uso visual sem in_hand/interação",
                "FALHA_DE_DETECCAO",
            )
        )
    else:
        rows.append(
            result_row(
                "E3",
                "E_mesa_uso.mp4",
                f"{p['t_start']}-{p['t_end']}s",
                "progressão timers",
                obs,
                "FALHOU",
                "Progressão incomplete",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        )
    # E4
    p = by_id["E4"]
    win = in_range(samples, max(p["t_start"], 78.0), p["t_end"])  # estável peito
    sm = summarize_window(win)
    obs = f"phone_maj={sm['phone'][0]} in_hand={sm['phone_in_hand_frac']:.0%} poss={sm['possible_phone_frac']:.0%} prob={sm['probable_phone_frac']:.0%}"
    if sm["possible_phone_frac"] >= 0.20 or sm["probable_phone_frac"] >= 0.10:
        rows.append(
            result_row(
                "E4",
                "E_mesa_uso.mp4",
                f"78-{p['t_end']}s (peito estável)",
                "visível/near; SEM possible/probable uso",
                obs,
                "FALHOU",
                "Peito contado como interação",
                "FALHA_DE_REGRA_OU_TIMER",
            )
        )
    else:
        rows.append(
            result_row(
                "E4",
                "E_mesa_uso.mp4",
                f"78-{p['t_end']}s (peito estável)",
                "visível/near; SEM uso",
                obs,
                "PASSOU",
                "Peito sem interação (presente no take)",
            )
        )
    return rows


def eval_P(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    phases = PHASES["videos"]["P1-P5.mp4"]["phases_visual"]
    rows = []
    for p in phases:
        win = in_range(samples, p["t_start"], p["t_end"])
        sm = summarize_window(win)
        clarity = p.get("clarity", "clara")
        obs = (
            f"phone_maj={sm['phone'][0]} in_hand={sm['phone_in_hand_frac']:.0%} "
            f"near_like={frac(win, lambda s: 'near' in str(s.get('phone_state') or '') or 'visible' in str(s.get('phone_state') or '')):.0%} "
            f"rej={sm['top_rejected'][:2]}"
        )
        detected = (
            sm["phone_in_hand_frac"] >= 0.20
            or sm["possible_phone_frac"] >= 0.20
            or sm["probable_phone_frac"] >= 0.15
            or any(
                x in str(sm["phone"][0] or "")
                for x in ("in_hand", "possible", "probable", "near", "visible")
            )
        )
        # ear reject would be bad for P1
        ear_reject = any("ear_region" in str(r[0]) for r in sm["top_rejected"])
        if p["id"] == "P5" and clarity == "fraca":
            rows.append(
                result_row(
                    "P5",
                    "P1-P5.mp4",
                    f"{p['t_start']}-{p['t_end']}s",
                    "mesa idle → pegar → in_hand",
                    obs,
                    "INCONCLUSIVO",
                    p.get("notes") or "Ação P5 visualmente fraca/ambígua",
                    "FALHA_DE_GRAVACAO",
                    True,
                )
            )
            continue
        if p["id"] == "P1" and ear_reject and not detected:
            rows.append(
                result_row(
                    "P1",
                    "P1-P5.mp4",
                    f"{p['t_start']}-{p['t_end']}s",
                    "in_hand; NÃO rejeitar ear_region",
                    obs,
                    "FALHOU",
                    "Celular na orelha rejeitado como fone",
                    "FALHA_DE_DETECCAO",
                )
            )
            continue
        if detected and not (p["id"] == "P1" and ear_reject and sm["phone_in_hand_frac"] < 0.1):
            rows.append(
                result_row(
                    p["id"],
                    "P1-P5.mp4",
                    f"{p['t_start']}-{p['t_end']}s",
                    "celular detectável / in_hand ou near com punho",
                    obs,
                    "PASSOU" if clarity != "parcial" or sm["phone_in_hand_frac"] + sm["possible_phone_frac"] >= 0.25 else "INCONCLUSIVO",
                    "Controle positivo OK" if clarity != "parcial" else "Oclusão parcial sutil",
                    None if clarity != "parcial" else "INCONCLUSIVO",
                    False,
                )
            )
        elif clarity in ("parcial", "fraca"):
            rows.append(
                result_row(
                    p["id"],
                    "P1-P5.mp4",
                    f"{p['t_start']}-{p['t_end']}s",
                    "celular associado",
                    obs,
                    "INCONCLUSIVO",
                    "Clareza visual limitada e/ou sem detecção clara",
                    "FALHA_DE_OBSERVABILIDADE" if not detected else "INCONCLUSIVO",
                    True,
                )
            )
        else:
            rows.append(
                result_row(
                    p["id"],
                    "P1-P5.mp4",
                    f"{p['t_start']}-{p['t_end']}s",
                    "celular detectável / in_hand",
                    obs,
                    "FALHOU",
                    "Controle positivo sem associação adequada",
                    "FALHA_DE_DETECCAO",
                )
            )
    return rows


def main() -> int:
    rows: List[Dict[str, Any]] = []
    mapping = [
        ("Iperfil", eval_I),
        ("F_digitando", eval_F),
        ("EXseria", eval_EXseria),
        ("EXnegativa", eval_EXneg),
        ("FoneGrande", eval_C),
        ("E_mesa_uso", eval_E),
        ("P1-P5", eval_P),
    ]
    missing = []
    for stem, fn in mapping:
        path = OUT / f"{stem}_raw.json"
        if not path.is_file():
            missing.append(stem)
            continue
        _, samples = load_samples(stem)
        rows.extend(fn(samples))

    report = {
        "missing_raw": missing,
        "rows": rows,
    }
    (OUT / "eval_rows.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")

    # markdown
    lines = [
        "# Relatório consolidado — validação TRI vídeos reais",
        "",
        "Pipeline: `RealtimeAnalyticsEngine` + `config.tri.yaml` (somente leitura).",
        "Faixas E/P: `visual_phases.json` (anotação visual pré-detector).",
        "",
        "| Cenário | Vídeo | Faixa analisada | Esperado | Observado | Resultado | Motivo |",
        "| ------- | ----- | --------------- | -------- | --------- | --------- | ------ |",
    ]
    for r in rows:
        obs = str(r["observado"]).replace("|", "/").replace("\n", " ")
        exp = str(r["esperado"]).replace("|", "/")
        mot = str(r["motivo"]).replace("|", "/")
        lines.append(
            f"| {r['cenario']} | `{r['video']}` | {r['faixa']} | {exp} | {obs} | **{r['resultado']}** | {mot} |"
        )

    def bucket(pred):
        return [r for r in rows if pred(r)]

    lines += ["", "### FECHADOS", ""]
    fechados = bucket(lambda r: str(r["resultado"]).startswith("PASSOU"))
    if not fechados:
        lines.append("- (nenhum)")
    for r in fechados:
        lines.append(f"- **{r['cenario']}** — {r['resultado']} — {r['motivo']}")

    lines += ["", "### PRECISAM DE NOVA GRAVAÇÃO", ""]
    regrav = bucket(lambda r: r.get("regravar") or r.get("causa") == "FALHA_DE_GRAVACAO")
    if not regrav:
        lines.append("- (nenhum nesta rodada, além dos faltantes abaixo)")
    for r in regrav:
        lines.append(f"- **{r['cenario']}** — {r.get('causa')} — {r['motivo']}")

    lines += ["", "### PRECISAM DE AJUSTE NO CÓDIGO", ""]
    code = bucket(
        lambda r: r["resultado"] == "FALHOU"
        and r.get("causa") in ("FALHA_DE_DETECCAO", "FALHA_DE_REGRA_OU_TIMER", "CONTRATO_DESALINHADO")
    )
    if not code:
        lines.append("- (nenhum nesta rodada)")
    for r in code:
        lines.append(f"- **{r['cenario']}** — causa `{r.get('causa')}` — {r['motivo']} — obs: {r['observado']}")

    lines += ["", "### INCONCLUSIVOS", ""]
    inc = bucket(lambda r: "INCONCLUSIVO" in str(r["resultado"]))
    if not inc:
        lines.append("- (nenhum)")
    for r in inc:
        lines.append(f"- **{r['cenario']}** — {r.get('causa')} — {r['motivo']}")

    lines += [
        "",
        "### AINDA FALTANTES",
        "",
        "- **A** — garrafa transparente",
        "- **L** — adiado (desalinhamento contrato/código)",
        "- **C** repetições 2/3 e 3/3 (se rep 1 passou)",
        "",
    ]
    if missing:
        lines += ["## RAW ausente", ""] + [f"- {m}" for m in missing] + [""]

    (OUT / "RELATORIO_CONSOLIDADO.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"rows={len(rows)} missing={missing}")
    print((OUT / "RELATORIO_CONSOLIDADO.md").read_text(encoding="utf-8")[:2500])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
