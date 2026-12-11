# MVP — VALIDAÇÃO OPERACIONAL CONCLUÍDA

**Data:** 2026-09-18  
**HEAD:** `9767851`  
**Evidências:** `experiments/smoke_e2e_sentimentos/piloto/final_offline_online/`

## Método offline (honesto)

- Firewall Windows outbound para o host do Simulator: **Acesso negado** (sem admin) → não usado.
- **Não** derrubamos a NIC do notebook (regra do roteiro).
- Usado override operacional **temporário**:
  - **anterior:** `https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events`
  - **temporário:** `http://127.0.0.1:1/blocked`
  - **restaurado:** URL Simulator real (confirmado no `.env` e Edge `lxp=simulator`)

Isso valida o contrato SyncWorker `pending → sent` com indisponibilidade do destino LXP, sem queda total de internet do host.

## Tabela PASS/FAIL

| Critério | Resultado |
|----------|-----------|
| câmera USB física | **PASS** (`cameras_online=1`, index `cam-web`/`2`) |
| identidade p01 | **PASS** |
| attendance_checkin real | **PASS** |
| outbox LXP criado | **PASS** |
| envio online ao Simulator | **PASS** |
| queda de conectividade (destino LXP) | **PASS** (override URL; NIC total NÃO usada) |
| evento pending durante offline | **PASS** |
| Edge continua funcionando offline | **PASS** (health ok, tracks/present) |
| retorno da conectividade | **PASS** (URL restaurada + restart) |
| retry automático | **PASS** (`pending→sent`) |
| evento sent | **PASS** |
| Simulator recebeu | **PASS** |
| exatamente 1 attendance_record | **PASS** (`count=1`) |
| idempotência | **PASS** (2 reenvios → 1 row) |
| dashboard OK | **PASS** (Playwright 7/7) |
| histórico/relatório OK | **PASS** |
| restart preserva session_id | **PASS** (`68b96c69-…` → mesmo UUID) |
| TRI intacto | **PASS** (`git diff` vision+tri vazio) |
| LXP produção intocado | **PASS** (só Simulator) |
| testes OK | **PASS** (33 passed) |
| build OK | **PASS** |

## IDs principais

### Online (Etapa 2–4)

| Campo | Valor |
|-------|-------|
| session_id | `843abe42-94f5-4b16-b999-a53b08924e0a` |
| checkin_event_id | `24dcb0fe-bc38-492f-a529-fe0cbd08c221` |
| confidence | 0.87 |
| edge_student_key | `p01` |
| event_id LXP | `lxp-att:24dcb0fe-bc38-492f-a529-fe0cbd08c221` |
| lesson_id | `lesson-8b-math-50` |
| external student | `ext-stu-001` |

### Offline → restore (Etapa 5–7)

| Campo | Valor |
|-------|-------|
| session_id | `68b96c69-1b12-4670-af26-09f43b217687` |
| checkin_event_id | `703c47bd-59f0-4c15-8e01-2880c5eb2079` |
| event_id LXP | `lxp-att:703c47bd-59f0-4c15-8e01-2880c5eb2079` |
| status offline | `pending` |
| status após restore | `sent` |
| attendance_id (Simulator) | `9ba25bae-ccb7-4e75-80b7-693b3eb4ad36` |
| idempotência row_count | `1` |

### Restart (Etapa 9)

| Campo | Valor |
|-------|-------|
| pre/post session_id | `68b96c69-1b12-4670-af26-09f43b217687` |
| same_uuid | `true` |

## Arquivos de evidência

- `01_precheck.json`
- `02_physical_online_checkin.json` … `04_simulator_online.json`
- `06_offline_block_attempt.json` (firewall negado)
- `07_offline_boot.json` … `14_offline_online_phase.json`
- `15_playwright.json` + `screenshots/`
- `16_restart.json`
- `FINAL_RESULTS.json` (este pacote)

## Não feito / limitações

- Queda **NIC completa** do notebook: **não executada** (pediria confirmação explícita).
- Firewall admin: **não disponível** nesta sessão.

Nenhuma alteração de produto/TRI nesta validação. Nenhum commit.
