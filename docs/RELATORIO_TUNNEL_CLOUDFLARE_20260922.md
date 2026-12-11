# Relatório — Restauração Cloudflare Named Tunnel

**Data:** 2026-09-22  
**Escopo:** somente infraestrutura Cloudflare (sem alteração de código/banco)

---

## Auditoria

| Check | Resultado |
|-------|-----------|
| cloudflared instalado | Sim · `2026.9.1` · `C:\Program Files (x86)\cloudflared\cloudflared.exe` |
| Certificado / login | OK (tunnel list funcionou) |
| Tunnel `presenca-edge` | Existe · ID `cf4c5452-a01c-4d32-a9ee-f6afae5c4f87` |
| Antes | **0 conexões ativas** (causa do HTTPS 530) |
| Ingress | `presenca.sistemadulino.com.br` → `http://127.0.0.1:8000` |
| Config | `%USERPROFILE%\.cloudflared\config.yml` |
| Origin :8766 | **Não** (correto) |

---

## Comando utilizado

```powershell
cloudflared tunnel --config "$env:USERPROFILE\.cloudflared\config.yml" --no-autoupdate run presenca-edge
```

## Processo ativo

| Campo | Valor |
|-------|-------|
| ProcessName | `cloudflared` |
| PID | `22660` |
| CONNECTOR | `461c1f34-2efa-4a57-b106-7072a69e8058` |
| Edges | `2xfor01`, `1xgru17`, `1xgru19` |
| Origin IP | `168.196.85.150` |

---

## Endpoints HTTPS

| URL | Status |
|-----|--------|
| `/health` | **200** · `status=ok` · FAISS on |
| `/dashboard` | **200** · React (`#root` + `/assets/index-`) · sem legado |
| `/gestor/` | **200** |
| `/m2/healthz` | **200** · `ok=true` · `test_hooks=false` |

---

## Fluxo completo (pós-tunnel)

| Check | Resultado |
|-------|-----------|
| Login HTTPS | OK (`gestor.demo@…`) |
| Ao vivo / aula formal | OK · `lesson-8b-math-50` · Turma Teste 1 |
| Presença | `present=1` · `attention_index` ~0.85 |
| Ingest A (heartbeat) | **200 ok** |
| LXP B outbox | `sent=1` · `pending=0` |

Playwright: `ok: true` com `PRESENCA_BASE=https://presenca.sistemadulino.com.br`

---

## Status final

**Tunnel restaurado.** HTTPS público operacional de volta para o Edge `:8000`.
