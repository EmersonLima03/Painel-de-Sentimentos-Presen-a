# Relatório — Preparação e validação MVP para piloto controlado

**Data:** 2026-09-18  
**Branch:** `feat/sentimentos-v1`  
**HEAD:** `085aaba` (+ working tree local, **sem commit**)  
**TRI âncora:** `0a213cf`  
**LXP produção:** intocado  
**Simulator:** `zasbmqwwkecmjbebejev`

---

## 1. O que foi auditado (Etapa 0)

| Item | Estado |
|------|--------|
| Branch / HEAD | `feat/sentimentos-v1` / `085aaba` |
| `git diff -- app/vision config.tri.yaml` | vazio |
| `git diff 0a213cf..HEAD -- app/vision config.tri.yaml` | vazio |
| Edge pré-piloto | `lxp=disabled`, `config.yaml` VGAF, câmera ok intermitente |
| Cloud Demo | alunos smoke sem mapa; 7 `active` órfãs (não apagadas) |
| Simulator | lessons 50/100; alunos `ext-stu-001..003` |

---

## 2. O que foi alterado

- Criada **Escola Piloto MVP** (opção A — isolamento sem apagar lab).
- Alunos homolog com mapa explícito `p01↔ext-stu-001` etc.
- Memberships gestor/professor na escola piloto.
- Lesson occurrence + room + camera cloud + enrollments.
- Rebind do device Edge `edge-demo-001` Demo → Piloto (para eliminar `school_mismatch`).
- `.env` local: `CLOUD_SCHOOL_ID` piloto + chaves `LXP_SIM_*` / `MODULE_LXP_MODE` (não commitado).
- `app/config.py`: `MODULE_LXP_MODE` reaplica **depois** do YAML (senão `modules.lxp: disabled` silenciava o env).
- Docs/runbook + scripts de boot e validação.

**Não alterado:** `app/vision/**`, `config.tri.yaml`, thresholds, phone_yolo, FusionEngine, LXP produção.  
**Não apagado:** Demo, Escola B, alunos E2E, sessões órfãs Demo.

---

## 3. Arquivos modificados

- `app/config.py`
- `docs/RUNBOOK_PILOTO_MVP.md` (novo conteúdo)
- `.env` (local; secrets — fora do Git)
- `config.yaml` já estava modificado no working tree (pré-existente; **não** usado como contrato TRI)

## 4. Arquivos novos

- `docs/RUNBOOK_PILOTO_MVP.md`
- `scripts/boot_edge_piloto.ps1`
- `scripts/piloto_physical_flow.py`
- `experiments/smoke_e2e_sentimentos/piloto/SEED_PILOTO_MVP.md`
- `experiments/smoke_e2e_sentimentos/piloto/run_playwright_piloto.cjs`
- Evidências JSON/PNG sob `experiments/smoke_e2e_sentimentos/piloto/`

---

## 5. Playwright

`PLAYWRIGHT_PILOTO.json`: **8/9 PASS**

| Caso | Resultado |
|------|-----------|
| edge_health | PASS |
| gestor_admin_nav | FAIL (nav Administração não encontrada após login — provável escola/role UI) |
| professor_nav / vê aula piloto / iniciar | PASS |
| live contexto pedagógico (turma/disciplina/sala) | PASS |
| histórico / relatório | PASS |
| Detalhes técnicos / IDs | P2 (padrão detectável na UI) |

---

## 6. Câmera física

| Observação | Classificação |
|------------|---------------|
| `cameras_online=1`, capture aberta (device_index=2) | PASS (hardware) |
| Face / track / `attendance_checkin` novo na sessão piloto (90s + 120s) | **NÃO OBSERVADO** (`present=0` contínuo) |
| Check-in histórico `p01` nesta máquina (sessões anteriores) | evidência prévia existe; não conta como PASS desta janela |

---

## 7. Fluxo câmera → Simulator

| Trecho | Classificação |
|--------|---------------|
| Câmera → identidade → check-in (físico agora) | **NÃO OBSERVADO** |
| Check-in sintético controlado na sessão piloto → `maybe_enqueue` → outbox → Simulator → `attendance_records` | **PASS** (mecanismo) |
| Mapa `p01→ext-stu-001`, `lesson-8b-math-50` | PASS |
| Idempotência (mesmo `event_id` 2–3×) | PASS |
| Ex.: `event_id=lxp-att:331743af-...` / `b394eb86-...` | evidência em `PIPELINE_SYNTHETIC.json` / `SYNC_AND_OFFLINE.json` |

---

## 8. Offline → online

| Tipo | Classificação |
|------|---------------|
| Queda real de NIC / internet do host | **NÃO OBSERVADO** (não derrubamos rede OneDrive/host) |
| Simulação controlada fail→ok no cliente LXP (1 falha + retry + 3º idempotente) | **PASS** (`SYNC_AND_OFFLINE.json`) |
| Sync product Sentimentos após rebind school | **PASS** (`class_session_upsert` `ce4031ce…` → `event_synced`; 7 snapshots no cloud) |

---

## 9. Histórico / Relatório

| Item | Classificação |
|------|---------------|
| Sessão piloto no cloud (`ce4031ce…`) | PASS |
| Snapshots (7) | PASS |
| Playwright Histórico + Relatório | PASS |
| Contexto pedagógico no Ao vivo sem precisar digitar session_id | PASS |
| IDs em “Detalhes técnicos” | P2 (não bloqueia) |

---

## 10. Tenant piloto

| Campo | Valor |
|-------|-------|
| school_id | `44444444-4444-4444-4444-444444444444` |
| nome | Escola Piloto MVP |
| Lab Demo/B | preservados |
| Device Edge | reatribuído ao piloto (documentado no seed) |

## 11. Mapa aluno → Edge → Simulator

| Cloud | edge_student_key | external_ref |
|-------|------------------|--------------|
| Homolog Edge p01 | p01 | ext-stu-001 |
| Homolog Edge p02 | p02 | ext-stu-002 |
| Homolog Edge p03 | p03 | ext-stu-003 |

Explícito; não inventado — alinhado ao seed do Simulator / Fase 5B.

## 12. SyncWorker / outbox

- Lane LXP ativa com `MODULE_LXP_MODE=simulator`.
- `lxp_attendance_event` enfileira e envia ao Simulator.
- Backlog grande de telemetria pending permanece (pré-existente).
- Após rebind, ingest Sentimentos sem `school_mismatch` para sessões piloto.

---

## 13–14. Testes / build

| Item | Resultado |
|------|-----------|
| Playwright piloto | PARTIAL (8/9) |
| Frontend `npm run build` | PASS |
| Overlay TRI no boot | PASS (`fer_onnx_loaded` / `expression_provider_selected=fer_onnx`) |
| `modules.lxp` | PASS (`simulator`) |

## 15. TRI

```
git diff -- app/vision config.tri.yaml
# (vazio)

git diff 0a213cf..HEAD -- app/vision config.tri.yaml
# (vazio)
```

## 16. LXP produção

Intocado. Homologação apenas em `zasbmqwwkecmjbebejev`.

## 17. Pendências reais (bloqueadores)

1. **Reconhecimento físico → attendance_checkin na sessão piloto** — NÃO OBSERVADO (câmera online, zero faces por >3 min). Sem isso, a chamada automática “da câmera” não está comprovada *nesta* preparação.
2. **Queda real de internet (NIC)** — NÃO OBSERVADO; só simulação de cliente LXP flaky.
3. **Playwright gestor → Administração** — FAIL nesta corrida (seleção de escola/UI); professor/piloto OK.

Não-bloqueadores / P2: IDs técnicos no header; sessões `active` órfãs no tenant Demo (não limpas de propósito).

---

### MVP AINDA NÃO PRONTO PARA PILOTO

**Bloqueadores reais:** (1) prova física câmera→checkin→Simulator nesta janela; (2) prova de queda real de rede; (opcional ops) estabilizar login gestor na escola piloto no Playwright/UI.
