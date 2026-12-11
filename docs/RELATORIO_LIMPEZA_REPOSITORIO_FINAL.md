# Relatório final — limpeza controlada do repositório Presença

**Data:** 2026-09-22  
**Status:** limpeza executada e validada  
**Produto operacional:** worktree `_facial_enroll_prod` · branch `feat/auth-saas-rbac` @ `1bd701c`  
**Checkout Cursor:** `Presenca` · branch `feat/m2-enrollment-production` @ `e2a0dad`

**Não feito nesta missão:** commit, push, merge, alteração de código de produto, banco, Supabase ou Cloudflare (apenas reinício operacional do tunnel/boot).

Pré-limpeza: [`RELATORIO_PRE_LIMPEZA_REPOSITORIO.md`](./RELATORIO_PRE_LIMPEZA_REPOSITORIO.md)

---

## Espaço liberado

| Escopo | Antes | Depois |
|--------|-------|--------|
| Pasta `Presenca` (checkout com labs) | **~15,22 GB** | **~1,12 GB** |
| Worktree `_facial_enroll_prod` | ~magro (~0,13 GB) | **~0,13 GB** (runtime intacto) |
| Archive `_archive/presenca-20260922` | — | **~12,12 GB** (movido, não apagado) |

**Liberado no working tree do checkout Presenca:** ≈ **14,1 GB**  
(≈ 12,4 GB movidos para archive + ≈ 1,94 GB `venv/` removido + cópias DB/logs/`results`).

**Nota de destino:** `D:\archive\...` indisponível neste host. Archive criado em:

`c:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\_archive\presenca-20260922\`

---

## Movidos para archive

| Origem | Destino | Tamanho | Data |
|--------|---------|---------|------|
| `Presenca/experiments/scenario_i_ai/` | `_archive/.../experiments/scenario_i_ai/` | 8423,8 MB | 2026-09-22 ~19:49 |
| `Presenca/experiments/ex_emotion_model_benchmark/` | `_archive/.../experiments/ex_emotion_model_benchmark/` | 2469 MB | 2026-09-22 ~19:49 |
| `Presenca/experiments/tri_manual_videos/input/` | `_archive/.../experiments/tri_manual_videos/input/` | 1438,1 MB | 2026-09-22 ~19:49 |
| `Presenca/experiments/tri_live_monitor/output/` | `_archive/.../experiments/tri_live_monitor/output/` | 69,7 MB | 2026-09-22 ~19:49 |
| `_facial_enroll_prod/results/` | `_archive/.../facial_enroll_prod_results/` | 6,3 MB | 2026-09-22 |

Manifestos: `MANIFEST_MOVE.txt`, `MANIFEST_REMOVED.txt` no archive.

---

## Removidos

### Ambientes recriáveis

- `Presenca/venv/` (~1937 MB)
- `Presenca/.pytest_cache/`
- `_facial_enroll_prod/.pytest_cache/`
- `Presenca/.wrangler/` (cache Cloudflare local)

### Logs (`*.log`)

Dezenas de logs em spikes, e2e_validation, tri_manual_videos/output, boot/results do facial (lista completa em `MANIFEST_REMOVED.txt`).

### Cópias de banco (não runtime)

| Arquivo | ~Tamanho |
|---------|----------|
| `experiments/smoke_e2e_sentimentos/dulino_edge_outbox_fix_copy.db` | 33,45 MB |
| `experiments/smoke_e2e_sentimentos/e2e_validation/edge_sync_retest.db` | 33,45 MB |
| `experiments/smoke_e2e_sentimentos/e2e_validation/edge_copy_for_sync.db` | 33,45 MB |
| `experiments/smoke_e2e_sentimentos/smoke_edge.db` | 0,2 MB |

**Não removido:** `data/dulino_edge.db` (runtime Edge no worktree produto).

---

## Preservados

### Produção / runtime

- `app/`, `frontend/src/`, `supabase/`, `tests/`
- `scripts/boot_edge_m2.ps1`, configs, `.env`
- `_facial_enroll_prod/data/dulino_edge.db` — **confirmado presente**
- Worktree `_facial_enroll_prod` (código produto)

### Homologação

- `experiments/smoke_e2e_sentimentos/modulo2_poc/` — **confirmado presente**

### Gitignore (ambos worktrees)

Incluído / mantido:

- `.wrangler/`
- `experiments/scenario_i_ai/`
- `experiments/ex_emotion_model_benchmark/`
- `experiments/tri_manual_videos/input/`
- `experiments/tri_live_monitor/output/`
- `*.log`
- `results/`

---

## Validações

| Check | Resultado |
|-------|-----------|
| Edge `/health` | **OK** — `status=ok`, `faiss=true`, HTTP 200 |
| Dashboard React | **OK** — `#root` + `/assets/`; sidebar com Ao vivo, Cadastro facial, LXP, Administração |
| M2 `/m2/healthz` | **OK** — `ok=true`, `test_hooks=false`, `yunet_model_present=true` |
| HTTPS `https://presenca.sistemadulino.com.br/dashboard` | **OK** |
| Auth | **OK** — login gestor via Playwright (`gestor.demo@sentimentos.test`); UI com Sair |
| Facial | **OK** — aba **Cadastro facial** presente pós-login |
| Aula | **OK** — Administração + Ao vivo; `ui_start_clicked=true`; lesson `lesson-8b-math-50` |
| LXP | **OK** — outbox `pending=0`, `sent=1`, `failed=0` |
| Ingest A | **OK** — heartbeat `200 inserted` |

Comandos usados: health HTTP, `smoke_ingest_device_auth.py`, `e2e_validate_ingest_a_pw.py`, live status, homolog LXP.

---

## Git (pós-limpeza)

- Nenhum commit criado.
- Alteração esperada da missão: `.gitignore` (ambos worktrees).
- Demais diffs/untracked pré-existentes **permanecem** (não fazem parte desta limpeza).
- Pastas-pai `experiments/tri_manual_videos/` e `experiments/tri_live_monitor/` podem ainda aparecer como untracked leves (conteúdo pesado já no archive + gitignore).

---

## Riscos / observações

1. **Archive no OneDrive** (não em `D:`) — mesmo volume; espaço em disco C: continua limitado se archive for mantido localmente.
2. **Worktrees extras** (`_integrate_m2_ux`, `_rc_fix_e2a0dad`) não foram limpos nesta missão.
3. **Checkout `Presenca` ≠ produto operacional** — boot/smoke válidos no `_facial_enroll_prod`.
4. Labs movidos são recuperáveis via `_archive/presenca-20260922/`; `venv` exige recriação se necessário.
5. Alterações de produto não commitadas nos worktrees: risco operacional de “working tree sujo”, não causado pela limpeza.

---

## Conclusão

O checkout Presença passou de **~15,22 GB → ~1,12 GB** sem perda de capacidade de produto. Labs pesados estão arquivados; temporários recriáveis foram removidos; Edge, Dashboard, M2, HTTPS, Auth, Facial e LXP validaram **OK** no worktree operacional.
