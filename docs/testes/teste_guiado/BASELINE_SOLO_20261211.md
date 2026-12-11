# Baseline solo do `/debug/vision` — 2026-12-11

Registro dos resultados do teste guiado por voz com **1 pessoa**. Serve de referência
para comparar versões futuras. O que **não** está validado está marcado explicitamente.

## Ambiente do teste

| Item | Valor |
|---|---|
| Pessoa | 1 (a mesma que operava o teste) |
| Câmera | Integrada do notebook, 1280x720, índice 0 (`config.yaml` local; a USB XWF-1080P não estava ligada) |
| Perfil do servidor | **Sala** (overlay `config.classroom.yaml`): `conf_threshold 0.35`, `bytetrack_classroom.yaml`, `weak_max_time_lost 3.5 s` |
| Runner | `teste_guiado/rodar_teste_guiado.py` (voz Windows SAPI pt-BR, só biblioteca padrão) |
| Fonte | `GET /api/v1/live/debug-snapshot` a cada 0,25 s |
| Critério | Reação em até 3 s **e** estado mantido em ≥ 80% da janela |
| Privacidade | Log sem imagem, nome, `student_id` ou embedding; pessoas só como `P1`, `P2` |

## Resultados aprovados (confiáveis)

| Cenário | Instrução | Reação | Sustentação | Observação |
|---|---|---|---|---|
| S0 | Cara normal | 0,26 s | 100% | Neutro estável; celular `not_detected` |
| S1 | Uma mão no rosto | 2,74 s | 100% | Perto do limite de 3 s |
| S4 | Olhos fechados | 0,56 s | 100% | Abertura 0,27 → 0,016 |
| S5 | Abrir os olhos | 1,78 s | 100% | |
| S6 | Sorrir | 1,85 s | 100% | `predominantly_positive` |
| S7 | Voltar ao normal | 0,22 s | 100% | |
| S8 | Pegar o celular | 0,57 s a 0,86 s | 100% | Alterna `phone_in_hand` (~48%) e `phone_near_person` |
| S9 | Cabeça baixa | 2,5 s | 100% | `head_down_short`, rosto não visível |
| S10 | Cabeça de frente | 0,13 s | 100% | |

## Reprovados ou não conclusivos

| Cenário | Resultado | Causa identificada |
|---|---|---|
| S3 tirar as mãos | 3,9 s, 75% | **Retenção de projeto**: `face_occlusion.clear_hold_seconds: 4.0` ("era 0.5"). Não é defeito |
| S8b guardar o celular | 5,4 s, 25% | Retenções somadas (provável, não medido por parcela): detecção 2,0 s + associação 2,0 s + inferência YOLO ~1,1 s |
| S2 duas mãos | Não distinguível | Oclusão usa só pulsos (`wrists_only_no_hand_landmarker`); uma ou duas mãos dão o mesmo estado |

Os dois reprovados seguem o mesmo padrão: **detecta rápido, demora a desfazer**.
É estabilidade contra oscilação, em conflito com o critério de 3 s.
Decisão pendente: manter as retenções ou reduzi-las.

## Qualidade da imagem medida

| Sinal | Valor | Leitura |
|---|---|---|
| Nitidez | 0,54 a 0,68 na rodada solo; 1,0 no E0 | Varia com o enquadramento |
| Iluminação | ~0,81 | Boa |
| Tamanho do rosto | 1,0 | Bom |
| `pose_visibility` | 0,60 | Só cabeça e ombros no quadro |
| `overall_observability` | 0,67 a 0,70 (solo); 0,782 constante (E0) | Acima dos portões nas duas rodadas |
| Portões de qualidade mínima | expressão e atenção 0,55; sonolência 0,60 | |

## Oscilação com a pessoa parada — causas identificadas (teste E0, 60 s parado)

Medido em `--fase estab` (226 amostras, 59,9 s): expressão `inconclusive` em 24 (10,6%, 4 episódios de 1,0 a 1,8 s);
sonolência `inconclusive` em 20 (8,8%, 5 episódios de 0,8 a 1,5 s); cabeça e atenção sem nenhuma troca. Expressão e
sonolência **nunca coincidiram**, ou seja, são mecanismos independentes.

**Não é qualidade de imagem.** Durante o E0 a observabilidade ficou constante em 0,782, acima de todos os portões
(0,55 e 0,60), e as amostras `inconclusive` tinham a mesma qualidade das demais. A hipótese anterior (margem curta
nos portões) e a de "poucas amostras por falta de qualidade" foram **refutadas**.

### Expressão — causa confirmada

- `analytics_track.py:1911-1914`: com o rosto em "repouso" (`frown_score < 0.28` e `smile < 0.42`) o código **limpa o
  buffer inteiro e guarda uma amostra só**, em todo ciclo. Por isso as amostras neutras têm `sample_count = 1` e não há
  suavização real.
- `analytics_track.py:2003-2004`: com menos de `expression_minimum_samples` (3 no yaml, 4 no código) o estado é `inconclusive`.
- Quando o `frown_score` sobe a 0,42 por 1 ou 2 ciclos (fora do repouso), o buffer tem 2 amostras e a expressão cai em `inconclusive`.
- Validação ao vivo (86 leituras): as 81 conclusivas tinham `sample_count 1` e `frown_score` entre 0,0 e 0,26; as 5
  `inconclusive` tinham `frown_score` 0,42 e `sample_count 2`. Correlação de 5 em 5.

### Sonolência — causa confirmada

- Motivo reportado: `eyes_observation_invalid` (`analytics_track.py:2270-2273`): com o EAR na faixa ambígua entre
  `deep_close_thr` e `eye_closed_ear_threshold` (0,18) e a cabeça de frente, os olhos viram "não observáveis".
- EAR de repouso da pessoa testada: mediana 0,224, só ~20% acima do limiar de 0,18; nos episódios caiu para 0,09 a 0,17.
  Nessa leitura ao vivo foram 44 de 108 amostras (41%).
- Piscada comum **não** gera `inconclusive`: gera `none` com `brief_blink_or_closed`.
- Contribuição da câmera: ruído de landmarks (câmera integrada 720p) empurra o EAR para a faixa ambígua. É fator
  agravante, não a causa única.

### Correções aplicadas (2026-12-11) — commitadas e validadas ao vivo (ver seção final)

Aplicadas nas duas worktrees (`_facial_enroll_prod` e `Presenca`), com o mesmo patch:

1. **Expressão** (`analytics_track.py`, ramo `resting_face`): zera só `positive`/`negative` e mantém `neutral`/`surprise`
   recentes (antes limpava o buffer inteiro). O fim de um sorriso continua voltando a neutra na hora (S6/S7).
2. **Sonolência**: tolerância de 3 s (`drowsiness.obs_invalid_hold_seconds`, `0` desliga) para EAR ambíguo com o
   rosto realmente de frente (`pitch` efetivo < 0,14), qualidade ok e estado anterior `none`. **Não** cobre o
   cenário F (olhar para baixo/teclado), cabeça baixa nem sono real: isso segue como antes.
3. **Testes**: `tests/test_oscilacao_parado_estavel.py` (10 testes). 4 deles reproduziam o defeito e falhavam antes da
   correção. Suítes completas: 367 passed em `_facial_enroll_prod` e 377 passed em `Presenca`.

**Limites conhecidos**
- A tolerância cobre 20 de 28 episódios `eyes_observation_invalid` medidos ao vivo (os com `head_forward`). Os outros 8
  vieram de `pose_inconclusive` (6) e `head_down_short` (2): causa diferente, **não tratada**.
- O limiar de repouso da expressão (`frown < 0.28`) não mudou; o platô de 0,42 de cara séria continua fora do "repouso",
  só que agora não zera mais o buffer.
- Retenções de oclusão (S3) e celular (S8b): **não tocadas**.

**Pendente:** reiniciar o servidor, rodar `--fase estab` e `--so S6,S7` e comparar com o baseline acima
(expressão 10,6% e sonolência 8,8% `inconclusive` em 60 s parado). As congelações de EX+/EX= em `docs/` pedem esse reteste.

## Multi-pessoa — NÃO validado

- O código é por pessoa: pose por recorte de cada pessoa, rastreador ByteTrack, vínculo de identidade, `hsemotion_max_batch 10`, `max_faces 20`.
- Riscos: custo cresce linear por pessoa (~80 a 90 ms de análise por pessoa); YOLO de celular já leva ~1,1 s com 1 pessoa; `FaceLandmarker` não é thread-safe.
- Plano de validação existente: `docs/CHECKLIST_SALA_MULTI_PESSOA.md` (rampa 1 → 3 → 5 → 10).
- Roteiro multi do runner: `--fase multi` (exige ≥ 2 pessoas no quadro).

## Como reproduzir

```powershell
python teste_guiado\rodar_teste_guiado.py --check
python teste_guiado\rodar_teste_guiado.py --fase solo
python teste_guiado\rodar_teste_guiado.py --fase solo --so S8,S8b
python teste_guiado\rodar_teste_guiado.py --fase estab
python teste_guiado\rodar_teste_guiado.py --fase multi
```

Antes de rodar: servidor em `127.0.0.1:8000`, celular fora do quadro até a voz pedir, rosto e mãos visíveis.

## Pendências conhecidas

- Multi-pessoa e múltiplas câmeras: não validados (ver `HANDOFF_MINI_PC.md`).
- S3 reprovado por desenho (retenção 2,0 s + reação humana); decidir critério.
- S2 (uma vs duas mãos) exige detector de mãos; hoje só há pulsos.
- `scripts/_gen_smoke_secrets.py` está rastreado e contém um JWT do Supabase (chave `anon`) escrito no código; não foi alterado.
- `config.yaml` com a troca de câmera do notebook (`rtsp_url "0"`) ficou só local e **não** vai ao GitHub.

## Validação ao vivo das correções (2026-12-11, servidor reiniciado 11:26 com código de `_facial_enroll_prod`)

Correções: (1) buffer de expressão preservado no ramo "resting"; (2) tolerância de ≤3 s para expressão neutra com buffer fino (`expression.inconclusive_hold_seconds`, nunca segura positiva/negativa); (3) tolerância de ≤3 s para sonolência com EAR ambíguo e cabeça de frente (`drowsiness.obs_invalid_hold_seconds`).

| Métrica (E0, 60 s parado) | Antes | Depois |
|---|---|---|
| expressão inconclusiva | 10,6 % | **0 %** |
| sonolência inconclusiva | 8,8 % | **0 %** |
| cabeça/atenção (mudanças) | 0 | 0 |

Regressão: S0, S6 (sorriso, 1,75 s, 100 %) e S7 (volta ao normal, 0,06 s, 100 %) APROVADOS.
Testes: `_facial_enroll_prod` 370 passed; `Presenca` 380 passed. Nada commitado nas duas cópias.
Limites: sonolência ainda pode ficar inconclusiva por `pose_inconclusive`/`head_down_short`; multi-pessoa não validado; S3/S8b (retenções de 4 s) e S2 (1 vs 2 mãos) seguem pendentes.


## Retenções encurtadas e validação final (2026-12-11, 11:40–11:52)

Mudanças de configuração (não de código): `face_occlusion.clear_hold_seconds` 4,0 → **2,0** (`config.yaml`, `config.tri.yaml`);
`phone.association_clear_hold_seconds` 2,0 → **1,0** (`config.tri.yaml`). `_PHONE_DETECT_HOLD_SECONDS` **permanece 2,0**:
é um valor congelado pelo teste `tests/test_t5_official_config.py` (baseline LIVE de 14/09) — não alterar sem decisão explícita.

| Cenário | Antes | Depois | Veredito |
|---|---|---|---|
| S8 pegar celular | 0,57–0,86 s | 1,25 s, 100% | APROVADO |
| S8b guardar celular | 5,37 s, 25% | **1,95 s, 100%** | APROVADO |
| S3 tirar mãos | 3,9 s, 75% | 3,87 s, 72,7% | **REPROVADO** (ver abaixo) |
| E0 60 s parado | 10,6%/8,8% inconclusivo | 0% / 0%, sem alternância | APROVADO |

**S3 continua reprovado e não é sinal de defeito novo.** O sistema contribui com ~2,0 s (a retenção) e o resto é a reação humana
(ouvir a instrução e baixar a mão, ~1,5 s). Com retenção de 2,0 s o piso prático é ~3,5 s. Só passaria de 3 s se a retenção
caísse para ≤1,0 s, o que reabre o risco de oscilação de oclusão. Decisão pendente: relaxar o critério do S3 para 4 s
**ou** aceitar a retenção atual. Não mudei o critério para aprovar.

**Armadilha do runner:** S3 só vale rodado logo depois do S1 (`--so S0,S1,S3`). Sozinho, as mãos já estão fora do rosto e ele
"passa" em 0,08 s por artefato. O mesmo vale para S8b, que exige S8 antes.

## Custo computacional medido (1 pessoa, notebook i5-11300H 4C/8T, GTX 1650 não usada pelo pipeline, câmera 1280x720)

Medido com `teste_guiado/medir_carga.py` (mediana / p95, ms por ciclo):

| Etapa | Mediana | p95 |
|---|---|---|
| `total_analytics` (por pessoa) | 78 | 101 |
| pose | 43 | 55 |
| landmarks | 20 | 26 |
| expressão | 16 | 27 |
| `person_detector` (YOLO, por frame) | 128 | 528 |
| `phone_detector` (YOLO, por ciclo) | **646** | 889 |
| CPU do Python (soma dos processos) | 448% de 800% | 681% |

Achado principal: **o detector de celular domina** (~650 ms) e o código roda 3 passadas por ROI **por pessoa** mais 1 passada
de quadro inteiro quando não acha celular, ou seja ~3N+1 inferências YOLO por ciclo, sem limite. Com 5 pessoas a estimativa
(extrapolada do código, **não medida**) é ~16 inferências (> 2 s/ciclo). A análise por pessoa (~78 ms) é pequena perto disso.

Mitigação adicionada: `vision.phone_yolo.max_roi_persons_per_cycle` (padrão 0 = sem limite, comportamento antigo; o overlay
`config.classroom.yaml` usa **2**, em rodízio). Para 1 pessoa nada muda. Para N > 2, cada pessoa tem o celular checado a cada
⌈N/2⌉ ciclos, então com retenção de 2 s o estado de celular pode oscilar em sala cheia: **não validado**, medir no mini PC.
