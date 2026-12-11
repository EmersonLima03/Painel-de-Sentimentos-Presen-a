# ESTUDO TÉCNICO — R2 FUSE para M2 (pré-migração)

**Status:** BLOQUEADO — evidência empírica de persistência **não obtida**.  
**Data:** 2026-09-21  
**Escopo:** somente `experiments/r2_fuse_probe/` — enrollment M2 **não alterado**.

## Referência oficial

- [Mount R2 buckets with FUSE](https://developers.cloudflare.com/containers/examples/r2-fuse-mount/)
- Adapter documentado: **tigrisfs**
- Credenciais: `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` como **secrets**; `R2_BUCKET_NAME` / `R2_ACCOUNT_ID` como vars
- Aviso oficial: *Object storage is not a POSIX-compatible filesystem… you should not expect native SSD-like performance.*
- Disco de Container sem FUSE: **efêmero** (sleep → fresh disk)

## Arquitetura alvo (Opção A)

```
Cloudflare Worker (m2-r2-fuse-probe | futuro m2-enrollment)
        ↓
Container (Durable Object + image)
        ↓
tigrisfs FUSE → R2 bucket exclusivo
        ↓
/m2/results  (symlink/mount)
        ↓
SQLite + .npy + .jpg (TEMP enrollment)
```

## Bloqueios que impediram o POC runtime

### B1 — R2 não habilitado na conta

```
wrangler r2 bucket create m2-enrollment-poc
→ ERROR 10042: Please enable R2 through the Cloudflare Dashboard.
```

Conta: **Gadelha Group** (`8b1296d8b57a61ac0d53c62cdbf054f5`).  
Ação humana: Dashboard → Storage & databases → R2 → Overview → completar checkout/subscription (R2 free tier disponível).

### B2 — Docker daemon parado

```
failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine
```

**Docker daemon está parado.**  
Sem Docker não há build da imagem do probe (nem deploy de Containers).

## O que foi preparado (sem executar)

| Artefato | Função |
|---|---|
| `Dockerfile` | Alpine/python + fuse + tigrisfs (padrão CF) + probe |
| `startup.sh` | Mount R2 → `/mnt/r2` → `/m2/results` |
| `probe_run.py` | write/verify txt, sqlite, npy, jpg + HTTP `/probe/*` |
| `src/index.js` | Worker Container exclusivo do probe |
| `wrangler.jsonc` | Worker `m2-r2-fuse-probe`, bucket var `m2-enrollment-poc` |
| `.env.example` | Placeholders (sem secrets) |

## Riscos técnicos já conhecidos (docs / engenharia) — ainda sem medição

| Risco | Impacto no M2 |
|---|---|
| FUSE ≠ POSIX / SSD | Latência alta em frames contínuos se writes síncronos no hot path |
| SQLite + object storage | Locking, journal, fsync podem falhar ou corromper sob FUSE — **precisa prova empírica** |
| 1 write/s por key (R2) | Muitos arquivos pequenos / rewrite do mesmo `.db` pode rate-limit |
| Sleep do Container | Com FUSE ok para dados no R2; sem FUSE perde tudo |
| Imagem M2 + torch | Probe usa python slim; M2 real precisa instance_type maior |

## Como rodar o POC (quando B1+B2 resolvidos)

1. Habilitar R2 no Dashboard.
2. Ligar Docker Desktop.
3. `npx wrangler r2 bucket create m2-enrollment-poc`
4. Criar R2 API Token → preencher `.dev.vars` (nunca Git).
5. `npx wrangler secret put AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (ou `.dev.vars` local).
6. Setar `R2_ACCOUNT_ID` em vars.
7. `npx wrangler deploy` **neste diretório do probe**.
8. `GET /probe/write` → forçar stop/sleep do container → novo start → `GET /probe/verify`.
9. Comparar hashes em `write_meta.json` vs `verify_meta.json`.

## Não feito (conforme pedido)

- Sem migração do enrollment
- Sem deploy do M2
- Sem commit
- Sem merge
- Sem tocar M1/M3/TRI/`app/vision`/`face_embeddings`/`reload_matcher`
