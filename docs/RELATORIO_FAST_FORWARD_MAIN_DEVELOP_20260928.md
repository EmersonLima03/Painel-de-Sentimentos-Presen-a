# Relatório — fast-forward de main e develop (2026-09-28)

**Repositório:** `origin` = `Painel-de-Sentimentos-Presen-a.git`  
**Modo:** atualização somente de ponteiros, fast-forward, sem force, sem rebase, sem merge, sem apagar refs, sem alterar código, Supabase, Cloudflare ou runtime.

---

## 1. Estado antes

| Ref | SHA |
|-----|-----|
| `main` / `origin/main` | `0c66bfe` |
| `develop` / `origin/develop` | `0c66bfe` |
| `feat/auth-saas-rbac` / `origin/feat/auth-saas-rbac` | `9ac45d9` |
| HEAD do worktree produto | `9ac45d9` |
| Working tree | `M docs/RELATORIO_FINAL_ORGANIZACAO_GIT.md` + `?? docs/RELATORIO_AUDITORIA_BASE_GIT.md` (preservados) |

`presenca/main` permaneceu `b387bc3` e não foi usado.

## 2. Pré-condições verificadas

Conferidas no remoto com `git ls-remote` imediatamente antes do push:

- `origin/main` = `0c66bfe`
- `origin/develop` = `0c66bfe`
- `origin/feat/auth-saas-rbac` = `9ac45d9`
- `git merge-base --is-ancestor main 9ac45d9` → sucesso
- `git merge-base --is-ancestor develop 9ac45d9` → sucesso
- `git log --left-right main...9ac45d9` e o equivalente de `develop`: somente commits `>` (lado do produto). Nenhum commit exclusivo de `main`/`develop`.
- Pai de `9ac45d9` = `667fc40`

## 3. Backups

| Marcador | Estado | Commit |
|----------|--------|--------|
| `backup-produto-auth-rbac-20260922` | já existia | `1bd701c` |
| `667fc40` | alcançável | baseline funcional |
| `9ac45d9` | alcançável | tip do produto |
| `pre-main-develop-fast-forward-20260928` | **criada e enviada** (não existia) | `9ac45d9` |

## 4. SHA anterior de main/develop

`0c66bfe5c1febf72a6a3a4783e2e18fd43b786b0`

## 5. SHA final

`9ac45d91a5516d104ecc8a4023673a63ed8adee4`

Local e remoto: `main`, `develop`, `feat/auth-saas-rbac`, `origin/main`, `origin/develop`, `origin/feat/auth-saas-rbac`.

## 6. Prova de fast-forward

O push registrou:

```
0c66bfe..9ac45d9  -> main
0c66bfe..9ac45d9  -> develop
```

Esse intervalo (`antigo..novo`) é o formato de fast-forward. Não houve `--force` nem `--force-with-lease`.

Ponteiros locais atualizados com `git fetch origin refs/heads/main:refs/heads/main` e o equivalente de `develop`, também `0c66bfe..9ac45d9`. `main` e `develop` não estavam em checkout em nenhuma worktree.

## 7. Branches preservadas

Nenhuma branch removida. Continuam: `feat/auth-saas-rbac`, `feat/m2-enrollment-production`, `feat/painel-de-sentimentos`, `feat/sentimentos-v1`, `tri/congelado-baseline-validado`, `archive/labs-20260922`, `origin/archive/integrate-m2-ux-wip-20260922` (`5ce84f2`).

## 8. Tags preservadas

Nenhuma tag removida ou movida. Permanecem `backup-produto-auth-rbac-20260922`, `baseline-fase-0`, `pre-spike-sanitized`, `pre-final-analytics-enable` e as tags `archive/*`. Nova: `pre-main-develop-fast-forward-20260928`.

## 9. Worktrees preservadas

| Worktree | Branch | HEAD |
|----------|--------|------|
| `Presenca` | `feat/m2-enrollment-production` | `e2a0dad` |
| `_facial_enroll_prod` | `feat/auth-saas-rbac` | `9ac45d9` |

Nenhuma worktree removida, recriada ou colocada em checkout.

## 10. Validações funcionais

Os serviços **já estavam fora** antes desta missão. Não houve reinício, por regra (não alterar runtime; não modificar código para religar).

| Check | Estado |
|-------|--------|
| Edge `/health` local | fora (conexão recusada) |
| HTTPS `/health` | Cloudflare **530** (origin inacessível) |
| Dashboard | fora (mesmo 530) |
| M2 `/m2/healthz` | fora |
| LXP local | fora |
| Ao vivo local | fora |
| Auth / facial / aula via Playwright | não executável: Edge local recusou conexão |
| Ingest (script cloud) | HTTP 200 `inserted` no script `smoke_ingest_device_auth.py` — não comprova o Edge local |

Isso é pendência de operação, separada do fast-forward Git.

## 11. Alterações feitas

- Tag `pre-main-develop-fast-forward-20260928` em `9ac45d9`, enviada ao `origin`.
- Fast-forward de `origin/main` e `origin/develop` de `0c66bfe` para `9ac45d9`.
- Fast-forward dos ponteiros locais `main` e `develop` para o mesmo commit.
- Este relatório (não commitado).

## 12. Alterações NÃO feitas

- Sem `reset --hard`, rebase, cherry-pick, merge, force push.
- Sem apagar branches ou tags.
- Sem commit da modificação em `docs/RELATORIO_FINAL_ORGANIZACAO_GIT.md`.
- Sem `checkout`/`restore`/`clean` no working tree.
- Sem alteração de código, Supabase, Cloudflare, banco ou worktrees.
- Sem uso de `presenca/main`.
- Sem merge do WIP `5ce84f2`.

## 13. Pendências

1. Runtime (Edge, M2, tunnel) estava desligado. Religar é uma ação operacional separada, com `scripts/boot_edge_m2.ps1` no worktree `_facial_enroll_prod`, quando for desejado.
2. Este relatório e `docs/RELATORIO_AUDITORIA_BASE_GIT.md` estão fora do commit `9ac45d9`.
3. `5ce84f2` continua só na ref lateral `origin/archive/integrate-m2-ux-wip-20260922` (não é ancestral de `main`, de propósito).
4. Checkout `Presenca` segue em `feat/m2-enrollment-production` (`e2a0dad`), ancestral do produto.

## Classificação (nada removido)

**Produto:** `main`, `develop`, `feat/auth-saas-rbac` — os três em `9ac45d9`.

**Histórico:** `tri/congelado-baseline-validado`, `origin/archive/integrate-m2-ux-wip-20260922`, tags backup/archive.

**Ancestrais / candidatas futuras:** `feat/sentimentos-v1`, `feat/painel-de-sentimentos`, `feat/m2-enrollment-production`, `archive/labs-20260922`.

## Marcos ainda alcançáveis a partir de `main`

`0c66bfe`, `f4173a9`, `28a191f`, `085aaba`, `065de8f`, `124beac`, `1bd701c`, `667fc40`, `9ac45d9`.  
`5ce84f2` alcançável pela branch/tag archive, não pela linha de `main`.
