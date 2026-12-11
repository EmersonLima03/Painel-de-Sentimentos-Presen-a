# Relatório — Correção ingest Supabase A (SyncWorker Product)

**Data:** 2026-09-22  
**Escopo:** somente lane Product → Supabase A  
**Sem alteração** de facial / FAISS / TRI / M2 / LXP B / fluxo de aula

---

## Causa raiz

O Edge enviava `DEVICE_TOKEN` correto (`?token=`), mas no Supabase A:

- `edge_devices = 0`
- `device_credentials = 0`

A function `ingest-events` faz SHA-256 do token e busca em `device_credentials`. Sem linha → **401 `invalid_or_revoked_token`**.

Fator agravante: `CLOUD_SCHOOL_ID` no `.env` apontava para escola inexistente (`4444…`), o que após o auth geraria **403 `school_mismatch`**.

---

## Correção aplicada (mínima)

| Ação | Detalhe |
|------|---------|
| Provisionar device | `edge-demo-001` na escola `aaaaaaaa-…` (Lab 7.0) |
| Credential | `token_hash = sha256(DEVICE_TOKEN)` ativo |
| `.env` | `CLOUD_SCHOOL_ID=aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1` |
| Outbox legado | scripts para reabrir failed + normalizar `school_id` |

**Não houve** mudança de código do SyncWorker/facial/TRI para este fix (auth era de dados).

Script reutilizável: `Presenca/scripts/provision_edge_device_e2e.sql`  
Smoke auth: `Presenca/scripts/smoke_ingest_device_auth.py`

---

## Evidências Supabase A

| Métrica | Antes | Depois |
|---------|-------|--------|
| `edge_devices` | 0 | **1** (`online`) |
| `device_credentials` ativos | 0 | **1** |
| Heartbeat ingest | 401 | **200 ok** |
| `class_sessions` | 0 | **2** (incl. aula formal `b17497bb-…` / `lesson-8b-math-50`) |
| `session_events` | 0 | **10+** |
| `session_report_snapshots` | 0 | **34** |
| Log `invalid_or_revoked` | frequente | **0** no boot atual |

Device live: `edge-demo-001` · `status=online` · `school_id=aaaaaaaa-…`

---

## Regressão

| Módulo | Status |
|--------|--------|
| Edge health / FAISS / 4 embeddings | OK |
| Aula formal `lesson_context` | OK (`lesson-8b-math-50`) |
| Presença Emerson | OK quando na câmera (`present=1` observado); pode ser 0 se sair do frame |
| TRI `attention_index` | OK (~0.85) |
| LXP B | OK (`outbox sent=1`, attendance `ext-stu-001`) |
| Biometria em B | Não enviada |

Playwright (localhost): login gestor + Ao vivo com turma/aula formal + Admin/Iniciar clicáveis.  
HTTPS público: **Cloudflare Tunnel 530** no momento (cloudflared não conectado) — Edge local OK.

---

## Arquivos tocados

- `Presenca/.env` — `CLOUD_SCHOOL_ID`
- `Presenca/scripts/provision_edge_device_e2e.sql` (novo)
- `Presenca/scripts/smoke_ingest_device_auth.py` (novo)
- `Presenca/scripts/_reopen_product_outbox.py` / `_normalize_outbox_school_id.py` / `_patch_outbox_school_id.py` / `e2e_validate_ingest_a_pw.py`
- Dados no Supabase A (INSERT device + credential)

---

## Status final

**Resolvido:** 401 eliminado · device provisionado · Product lane sincroniza sessões/eventos/snapshots para A · LXP B intacto.

**Pendência ops:** reiniciar/confirmar `cloudflared` named tunnel → `127.0.0.1:8000` para HTTPS público voltar (não bloqueia sync A).
