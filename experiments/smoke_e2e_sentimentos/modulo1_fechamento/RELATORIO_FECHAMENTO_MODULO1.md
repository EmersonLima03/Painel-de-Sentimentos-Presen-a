# Relatório — Fechamento Módulo 1 (Emoções e Dashboard)

**Data:** 2026-09-18  
**Âncora TRI:** `0a213cf`  
**Branch:** `feat/sentimentos-v1`  
**Conclusão:** **MÓDULO 1 FECHADO**

---

## 1. Critérios de aceite

| Requisito | Resultado | Evidência |
|---|---|---|
| Neutra validada | **PASS** | Live `expression_window=predominantly_neutral`; KPI climate; `climate_label_pt`; sessão limpa `dc4db1a7…` |
| Positiva validada | **PASS** | `observation_profile.expression_positive_seconds=14.6` na sessão limpa; histórico prévio com amostras `predominantly_positive` |
| Negativa como não fechada | **PASS** | Pipeline/UI ainda expõem bucket Negativa quando o TRI emite; **não** tratada como MVP fechado nesta etapa |
| Cenários ≠ emoções | **PASS** | UI: “Expressões aparentes” separado de “Atenção agora” / Sinais comportamentais |
| Celular | **PASS** | Sessão anterior da fase: `possible_phone_interaction` (2); nesta sessão limpa **não reobservado** ao vivo |
| Cabeça baixa | **NÃO OBSERVADO** | `head_down` = 0s nesta execução (contrato presente) |
| Oclusão / mão no rosto | **PASS** | `face_occluded_persistent` observado na sessão `869d9b47…` |
| Drowsiness | **PASS** | `possible_drowsiness` na sessão anterior da fase |
| Dashboard Ao Vivo | **PASS** | Playwright + API live |
| Timeline | **PASS** | Após ajuste de rótulo pedagógico |
| Relatório | **PASS** | `/sessions/{id}/summary` clima + sinais separados |
| Histórico / snapshot | **PASS*** | Snapshot local + painel Histórico abre; *sync cloud com FK falhando (limitação)* |
| Linguagem pedagógica | **PASS** | Labels PT; disclaimer de não-diagnóstico |
| Sem jargão TRI no dashboard | **PASS** | Playwright sem yolo/bytetrack/hsemotion/…; `/debug/vision` permanece separado |
| TRI intacto | **PASS** | `git diff` vazio em `app/vision` e `config.tri.yaml` |
| Build | **PASS** | `npm run build` exit 0 |
| Testes | **PASS** | 27 passed (suite M1 + live_session) |

\*Histórico cloud: outbox tenta sync, mas ingest retorna FK `session_id` — ver problemas.

---

## 2. Cadeia validada (sem alterar TRI)

```
TRI (fer_onnx + phone_yolo) → live tracks/KPIs → eventos/cenários
  → Ao Vivo (expressão + atenção agora)
  → Timeline pedagógica
  → Relatório/summary/snapshot local
  → Painel Histórico (UI)
```

`/debug/vision` mantido como ferramenta técnica.

---

## 3. Problemas classificados

| ID | Classe | Descrição | Ação |
|---|---|---|---|
| P1 | **AJUSTE DE PRODUTO** (corrigido) | Troca de sessão vazava `climate_samples` / `events_seen` → relatório misturava aulas | `bind_session_id` limpa acumuladores; `end` chama `reset`; API filtra por `session_id` |
| P2 | **AJUSTE DE PRODUTO** (corrigido) | Timeline usava `type=event_opened` em vez de `label` → texto cru | `SessionTimeline` usa `event_type \|\| label \|\| type` |
| P3 | **LIMITAÇÃO DE AMBIENTE** | Sync cloud: FK `session_events` / `session_report_snapshots` (sessão ausente no cloud) | Não alterada arquitetura de sync (fora do escopo) |
| P4 | **MELHORIA FUTURA** | `CloudHistoryPanel` ainda mostra JSON bruto do snapshot | Sem mudança nesta fase |
| P5 | **NÃO OBSERVADO** | Cabeça baixa não ocorreu fisicamente nesta execução | Sem forçar TRI |

---

## 4. Arquivos alterados (produto ao redor do TRI)

| Arquivo | Motivo |
|---|---|
| `app/services/live_session.py` | Isolamento ao trocar sessão + `session_id` nos eventos |
| `app/api/v1.py` | Timeline / behavioral-events filtrados por sessão |
| `app/main.py` | `reset()` após snapshot final no end |
| `frontend/src/components/ui/SessionTimeline.tsx` | Rótulo pedagógico do evento |
| `tests/test_live_session_dashboard.py` | Teste de não-vazamento entre sessões |
| `experiments/smoke_e2e_sentimentos/modulo1_fechamento/**` | Evidências + Playwright M1 (não produto) |

**Nenhum** arquivo em `app/vision/**` ou `config.tri.yaml`.

---

## 5. Confirmação TRI intacto

```
git diff -- app/vision config.tri.yaml          → vazio
git diff 0a213cf..HEAD -- app/vision config.tri.yaml → vazio
git log 0a213cf..HEAD -- app/vision config.tri.yaml → sem commits
```

---

## 6. Testes e build

| Suite | Resultado |
|---|---|
| `tests/test_live_session_dashboard.py` (+ isolation) | PASS |
| `tests/test_emotion_mapping.py` | PASS |
| `tests/test_sentimentos_persistence_contract.py` | PASS |
| `tests/test_phone_yolo_module_guard.py` | PASS |
| `tests/test_fase6_lesson_context.py` | PASS |
| **Total** | **27 passed** |
| Frontend `npm run build` | **PASS** |
| Playwright M1 | **13/13 PASS** (`playwright_m1.json` + `ui/*.png`) |

Reteste isolamento (pós-fix): `isolation_retest.json` → `isolation_ok=true`, `foreign_session_events=0`, `climate_history` só da sessão atual.

---

## 7. Evidências principais

- `experiments/smoke_e2e_sentimentos/modulo1_fechamento/api/isolation_retest.json`
- `experiments/smoke_e2e_sentimentos/modulo1_fechamento/api/live_samples.json`
- `experiments/smoke_e2e_sentimentos/modulo1_fechamento/api/sess_summary.json` (sessão longa pré-fix)
- `experiments/smoke_e2e_sentimentos/modulo1_fechamento/playwright_m1.json`
- `experiments/smoke_e2e_sentimentos/modulo1_fechamento/ui/02_ao_vivo.png` (e demais)

---

## 8. Conclusão

**MÓDULO 1 FECHADO**

Emoções MVP **Neutra** e **Positiva** validadas de ponta a ponta; **Negativa** permanece fora do fechamento; cenários comportamentais separados; dashboard pedagógico sem jargão TRI; TRI congelado intacto; build e testes OK.  
Dois ajustes de produto (isolamento de sessão + rótulo da timeline) foram aplicados fora do TRI.  
Cabeça baixa ficou **NÃO OBSERVADA** nesta execução. Sync cloud de snapshot permanece com falha de FK (limitação de ambiente / fora do escopo de sync).

**Sem commit** — aguardando sua aprovação.
