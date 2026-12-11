# Investigação — check-in físico p01 (Escola Piloto MVP)

**Data:** 2026-09-18  
**Escopo:** somente fluxo câmera → Simulator. TRI intocado.

---

## 1. Ponto exato onde o fluxo estava “parando” (janela anterior)

**Parada: face/track (ambiente), não cadastro/TRI/LXP.**

Na preparação do piloto (~15:40–15:45 UTC-ish), com `cameras_online=1` e `MODULE_LXP_MODE=simulator`:

- `present=0`, `visible=0`, `tracks=[]` por 90s+120s
- **nenhum** `attendance_checkin` novo

Ou seja: a cadeia nem chegava em identidade/check-in porque **não havia rosto no frame**.

Não era:

- mapa (`p01→ext-stu-001` já existia no contexto)
- school_mismatch (já corrigido no device)
- LXP disabled (estava `simulator`)
- TRI/thresholds

Evidência posterior (mesmo dia, ~16:58 e ~17:07): com pessoa na USB, o fluxo completo ocorre.

---

## 2. Causa

**Classificação: câmera/ambiente**

- Device index USB: `cam-web` / `rtsp_url: "2"` (config.yaml local)
- Sem pessoa enquadrada → sem track → sem check-in
- Quando há pessoa alinhada ao template `p01` → match + check-in

Não há evidência de bug TRI.

---

## 3. Correção aplicada (mínima, fora do TRI)

Única correção de produto nesta investigação (regressão de teste após `.env` com LXP_*):

- `app/integrations/attendance_lxp.py` — `LxpAttendanceClient` respeita `base_url=""` / `token=""` explícitos (não cair no settings do `.env`)

Nenhuma alteração em visão/TRI/thresholds.  
Nenhum patch para “forçar” reconhecimento.

---

## 4. Resultado do novo teste físico (você na câmera)

**PASS** — evidência: `experiments/smoke_e2e_sentimentos/piloto/PHYSICAL_CHECKIN_INVESTIGATION.json`

| Etapa | Resultado |
|-------|-----------|
| cameras_online | 1 |
| frame / track | `p01` presente |
| identity | `p01` conf ~0.89 |
| attendance_checkin | emitido |
| lxp_attendance_event | `sent` |
| Simulator attendance_records | 1 row |
| idempotência (2 reenvios) | 1 row |

---

## 5. IDs do fluxo completo

| Campo | Valor |
|-------|-------|
| session_id | `94cd940e-8515-4251-8a3c-d33ac688053b` |
| school_id (contexto) | `44444444-4444-4444-4444-444444444444` |
| checkin_event_id | `8b728c11-81d5-4c5b-8e43-6ee2fdaccfcc` |
| edge_student_key | `p01` |
| external_ref / student_id LXP | `ext-stu-001` |
| lesson_id | `lesson-8b-math-50` |
| event_id (outbox LXP) | `lxp-att:8b728c11-81d5-4c5b-8e43-6ee2fdaccfcc` |
| attendance_id (Simulator) | `9ba25bae-ccb7-4e75-80b7-693b3eb4ad36` |
| outbox LXP status | `sent` |

Auditoria estática também confirmou:

- p01 cadastrado na Escola Piloto com `external_ref=ext-stu-001`
- enrollment ok
- edge device na Escola Piloto
- templates Edge: `p01` com 3 embeddings

---

## 6–7. Simulator / idempotência

- HTTP 200; `status=present`; `source_event_id` = event LXP acima
- Reenvio 2× do mesmo event_id → continua **1** registro (`row_count=1`)

---

## 8–11. Testes / build / TRI / LXP prod

| Item | Resultado |
|------|-----------|
| pytest (lxp + phone guard + persistence + sync + fase6) | **33 passed** (após fix do client) |
| `npm run build` | PASS |
| `git diff -- app/vision config.tri.yaml` | **vazio** |
| LXP produção | intocado (só `zasbmqwwkecmjbebejev`) |

---

## Leitura operacional

O “NÃO OBSERVADO” da preparação do piloto **não era falha de mapeamento nem de TRI**: era ausência de rosto na janela de observação. Com a USB enquadrando a pessoa (template `p01`), o fluxo físico completo até o Simulator funciona.
