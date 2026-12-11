# Relatório — Auditoria de base Git (main × develop × produto)

**Data:** 2026-09-28  
**Modo:** somente leitura (sem commit, push, merge, rebase, reset, delete, boot ou alteração de banco/Supabase/Cloudflare)  
**Repositório:** `origin` = `Painel-de-Sentimentos-Presen-a.git`  
**Segundo remoto:** `presenca` = `Presenca.git` (só `presenca/main` @ `b387bc3`, um commit atrás de `origin/main`)

---

# 1. Estado atual

| Item | Valor |
|------|--------|
| Worktree produto | `_facial_enroll_prod` |
| Branch produto | `feat/auth-saas-rbac` |
| HEAD local/remoto | **`9ac45d9`** (2026-09-22) — docs do relatório de organização |
| Baseline funcional pedida | **`667fc40`** — *feat: stabilize production SaaS auth RBAC facial and LXP baseline* |
| `main` | `0c66bfe` (2026-07-22) = `origin/main` = `origin/HEAD` |
| `develop` | `0c66bfe` (2026-07-22) = `origin/develop` |
| Worktrees | `Presenca` @ `e2a0dad` (`feat/m2-enrollment-production`); `_facial_enroll_prod` @ `9ac45d9` |

`main` e `develop` apontam para **o mesmo commit**. Não há divergência entre elas.

`9ac45d9` é filho direto de `667fc40` (1 arquivo de documentação). O conteúdo funcional do produto está em `667fc40`; o ponteiro oficial atual é `9ac45d9`.

Working tree do produto: uma modificação local não commitada em `docs/RELATORIO_FINAL_ORGANIZACAO_GIT.md` (não faz parte desta auditoria e não foi alterada aqui).

---

# 2. Comparação main × develop × feat/auth-saas-rbac

| | main | develop | produto `667fc40` | HEAD `9ac45d9` |
|--|------|---------|-------------------|----------------|
| Commit | `0c66bfe` | `0c66bfe` (idêntico) | `667fc40` | `9ac45d9` |
| Data | 2026-07-22 | 2026-07-22 | 2026-09-22 20:10 | 2026-09-22 20:28 |
| Commits na branch | 5 | 5 | 54 | 55 |
| Commits exclusivos vs produto | **0** | **0** | — | +1 doc em relação a `667fc40` |
| Produto à frente | 50 (`9ac45d9`) / 49 (`667fc40`) | igual a main | — | — |
| Ancestral do produto? | **sim** | **sim** | sim (do HEAD) | tip |
| Divergência de histórico | não | não | linha única a partir de `0c66bfe` | igual |
| Código mais novo que o produto | **não** | **não** | — | só o doc `9ac45d9` |
| Código do produto ausente aqui | **todo o produto pós-julho** | **todo o produto pós-julho** | — | — |

Diff `main` → `9ac45d9`: **415 arquivos**, +78.256 / −1.822 linhas.  
Diff `main` → `667fc40`: **414 arquivos**, +78.114 / −1.822 linhas.

`main` **não tem pasta `frontend/`**. É o MVP edge de julho (reconhecimento, engajamento, relatórios, sync), antes do Dashboard React, M2, Auth SaaS, aula formal e LXP de produto.

Não há commits em `develop` que não estejam no produto. Há dezenas de commits no produto que não estão em `develop`.

---

# 3. Matriz de funcionalidades

Legenda: **SIM** = presente no tree daquele commit. `main` = `develop`. Produto = `667fc40` (igual em `9ac45d9`, salvo o relatório extra).

| Funcionalidade | main / develop | produto `667fc40` |
|---|---|---|
| Dashboard React | NAO | SIM (`frontend/src/App.tsx`, `AppSidebar`) |
| Ao vivo / Relatórios / Escola / Histórico | NAO (sem React) | SIM (shell do dashboard) |
| Cadastro facial (UI) | NAO | SIM (`FacialEnrollmentView`) |
| LXP (UI homolog) | NAO | SIM (`LxpHomologView`) |
| Administração | NAO | SIM (`AdminShellView`) |
| Configurações (shell) | NAO | SIM (sidebar do produto) |
| Supabase Auth / Login / Logout | NAO | SIM (`AuthContext`, `LoginView`) |
| RBAC (GESTOR, COORDENADOR, PROFESSOR, MONITOR, ADMIN_REDE) | NAO | SIM (migration `20260922120000`) |
| ROOT / plataforma | NAO | SIM (`RootPlatformView`, `platform-admin`) |
| Facial student-centric + invite | NAO | SIM (enrollment M2 + migrations) |
| YuNet / FaceNet / FAISS / matcher reload | parcial no MVP `app/` (sem stack M2/FAISS de produto) | SIM |
| `face_embeddings` / `edge_student_key` / revoke | NAO | SIM |
| Aulas planejadas / iniciar / encerrar / lesson context | NAO | SIM (`lesson_context.py`, admin) |
| TRI / M1 / presença / agregadores | NAO neste tip (vieram **depois** de `main`, e **estão** no produto) | SIM (ancestrais `ee2d2e1`…`28a191f` e seguintes) |
| LXP Supabase B / outbox / SyncWorker | worker antigo existe (`app/sync/worker.py`) | SIM (lane isolada + outbox de produto) |
| Isolamento A/B | NAO | SIM (`worker.py` no baseline) |
| `boot_edge_m2.ps1` | NAO | SIM |
| Cloudflare / health / M2 healthz / build React | NAO como operação atual | SIM (docs + boot + proxy M2 no baseline) |
| Migrations Supabase | **0** | **10** |

HTTPS do túnel é operação de runtime (Cloudflare), não um commit de `main`. A documentação e o boot que sustentam essa operação estão no produto, não em `main`/`develop`.

---

# 4. Histórico funcional

História **linear**. `main`/`develop` (`0c66bfe`) são a raiz. Tudo abaixo está **contido** em `667fc40` / `9ac45d9`.

| Etapa | Commit representativo | Assunto |
|-------|------------------------|---------|
| MVP edge (ponta de main/develop) | `0c66bfe` | consolida MVP edge com engajamento, relatórios e sync |
| Baseline Fase 0 | `f4173a9` (`baseline-fase-0`) | arquitetura, métricas, gate |
| Multimodal experimental estacionado | `90ba6c6` (`pre-spike-sanitized`) | scaffolds sem conclusão |
| Pré-analytics | `0b32976` (`pre-final-analytics-enable`) | checkpoint |
| Pipeline pessoa / TRI inicial | `c984644` → `98a9daa` | person-first, dashboard TRI |
| TRI congelado | `ee2d2e1` → `28a191f` | baseline LIVE + blindagem phone YOLO |
| Sentimentos / schema / ingest | `0b37347` → `9a2de69` | migrations, outbox, auth cloud inicial |
| Admin escolar + sessão | `93ee0a5` → `05fc94c` | CRUD gestor, resume de sessão |
| Aula / lesson context TRI | `085aaba` | Fase 6 lesson context |
| LXP homolog | `3dc17b2` → `3b46d5a` | simulador + dashboard LXP |
| M2 isolado | `09f72ed` → `e2a0dad` | módulo 2 + nota HTTPS |
| M2 no dashboard + roster | `3204065` → `065de8f` | mesmo host + roster Supabase A |
| Enrollment produção / matcher | `3c0c38b` → `124beac` → `823001b` | YuNet healthz, face_embeddings, testes |
| Boot estável | `1bd701c` | tag `backup-produto-auth-rbac-20260922` |
| Baseline SaaS/RBAC/Facial/LXP | **`667fc40`** | produto funcional consolidado |
| Relatório de organização | `9ac45d9` | só documentação |

Nenhuma etapa dessa cadeia ficou só em outra branch. A única exceção fora da linha é o WIP `5ce84f2` (ver seção 6).

---

# 5. Commits importantes

**No produto e ausentes de main/develop (amostra da ponta):**

- `667fc40` — baseline Auth/RBAC/Facial/LXP
- `1bd701c` — boot e validação de dashboard
- `124beac` — identidade facial em `face_embeddings` + reload do matcher
- `065de8f` — roster real Supabase A
- `085aaba` — lesson context operacional
- `28a191f` — TRI congelado
- `0b37347` — schema Sentimentos v1

**Em develop/main e ausentes do produto:** nenhum.

**Único commit relevante fora da linha do produto:**

- `5ce84f2` — WIP do worktree `_integrate_m2_ux` (7 arquivos de enrollment/boot/docs). Preservado em `origin/archive/integrate-m2-ux-wip-20260922` e na tag homônima. O produto reescreveu esses arquivos depois (`enrollment_ops_sync.py` / `enrollment_store.py` / `boot_edge_m2.ps1` diferem em ~1.042 linhas em relação a esse WIP). Não é a base; é snapshot lateral.

---

# 6. Divergências

| Comparação | Resultado |
|------------|-----------|
| `main` vs `develop` | **zero**. Mesmo SHA. |
| `origin/main` vs `origin/develop` | **zero**. Mesmo SHA. |
| `main` vs produto | fast-forward possível: produto é descendente direto. Sem histórico paralelo. |
| `667fc40` vs `9ac45d9` | 1 commit de documentação. |
| `feat/m2-enrollment-production` (`e2a0dad`) | ancestral. **0** commits exclusivos. Produto está 9 commits à frente do HEAD. |
| `feat/sentimentos-v1` (`3b46d5a`) | ancestral. **0** exclusivos. Produto +11 até o HEAD. |
| `feat/painel-de-sentimentos` | ancestral. **0** exclusivos vs produto. Local está 2 commits à frente de `origin/feat/painel-de-sentimentos` (`66e3277`, `98a9daa`), e esses 2 **já estão** na história do produto. |
| `tri/congelado-baseline-validado` | ancestral. **0** exclusivos. |
| WIP `5ce84f2` | **1** commit que o produto não contém. |

Não existe código mais novo em `develop` do que no produto.

---

# 7. Riscos

1. **Usar `develop` ou `main` como base de feature agora apaga o produto na prática.** O branch novo nasceria em `0c66bfe`, sem React, sem RBAC, sem M2, sem aula formal, sem as 10 migrations.
2. **Merge futuro produto → `main` ou → `develop` é fast-forward.** Não há commits do outro lado. Conflitos de conteúdo: **nenhum**, desde que seja fast-forward (ou merge sem commits locais nessas branches). Não é necessário rebase.
3. **Merge do WIP `5ce84f2` para o produto** sim teria sobreposição nos 7 arquivos de enrollment/boot. Não fazer. A linha do produto já seguiu depois de `065de8f`.
4. **`presenca/main` (`b387bc3`)** está atrás de `origin/main`. Não é o produto. Não promover esse remoto como base.
5. Checkout `Presenca` continua em `feat/m2-enrollment-production` (`e2a0dad`), 9 commits atrás do produto. Editar ali não edita o produto operacional.
6. Working tree sujo no produto (1 doc) não muda o veredito dos commits.

Arquivos que um merge *não-FF inventado* (cherry-pick invertido, checkout de `main` por cima) poderia regredir: `frontend/**`, `app/services/lesson_context.py`, `app/sync/worker.py`, `app/m2_proxy.py`, `supabase/migrations/**`, `supabase/functions/**`, `scripts/boot_edge_m2.ps1`, `experiments/.../modulo2_poc/**`. No fast-forward correto, esses arquivos **entram**; não são sobrescritos pelo julho.

---

# 8. Branches que devem ser preservadas

| Ref | Motivo |
|-----|--------|
| `feat/auth-saas-rbac` (+ `origin`) | produto oficial |
| `main` / `develop` (+ `origin`) | nomes de base; hoje desatualizados, mas não apagar |
| `tri/congelado-baseline-validado` | marco histórico nomeado do TRI (já contido no produto; o nome da baseline deve permanecer) |
| `origin/archive/integrate-m2-ux-wip-20260922` | **único** commit fora da linha (`5ce84f2`) |
| Tags `backup-produto-auth-rbac-20260922`, `baseline-fase-0`, `pre-spike-sanitized`, `pre-final-analytics-enable`, `archive/*` | recuperação de marcos |
| `feat/m2-enrollment-production` | enquanto o worktree `Presenca` existir (ponteiro do checkout; conteúdo já no produto) |

---

# 9. Branches candidatas a arquivamento futuro

Não remover agora. Candidatas **depois** de `main` apontar para o produto:

| Branch | Motivo |
|--------|--------|
| `feat/sentimentos-v1` | ancestral, sem remoto, sem commit exclusivo |
| `feat/painel-de-sentimentos` | ancestral; remoto está 2 commits atrás, mas esses commits já estão no produto |
| `feat/m2-enrollment-production` | ancestral; só precisa viver enquanto o worktree `Presenca` a usar |
| `archive/labs-20260922` | ponteiro duplicado de `667fc40` (metadados já no histórico do produto) |

**Não arquivar** `origin/archive/integrate-m2-ux-wip-20260922` sem outro ponteiro: é o único commit órfão da linha principal.

---

# 10. Estrutura Git recomendada

**Hoje a realidade é a Opção B.**

- `feat/auth-saas-rbac` @ `9ac45d9` (funcional em `667fc40`) = produto atual.
- `main` = nome de produção, conteúdo de julho, **não** pronto.
- `develop` = **não** é base de desenvolvimento. É alias de `main`.

**Opção A só passa a ser verdadeira depois de um fast-forward** de `main` e `develop` até `9ac45d9` (ou até `667fc40`, se o commit de doc ficar de fora de propósito). Esse fast-forward não reescreve história e não gera conflito, porque `0c66bfe` é ancestral.

Não recomendo uma terceira linha. Não há conteúdo em `develop` para preservar em paralelo.

---

# 11. Próximo passo recomendado

Não executar nesta auditoria.

1. Tratar `feat/auth-saas-rbac` como única base de novas features **até** o fast-forward.
2. Quando for oficializar: fast-forward de `main` e de `develop` para `9ac45d9` (produto + relatório) **ou** para `667fc40` (só baseline funcional). Preferência técnica: **`9ac45d9`**, para o tip publicado coincidir com o tip da branch.
3. Abrir features novas a partir desse tip (`feature/*`), não a partir de `develop` atual.
4. Manter a tag `backup-produto-auth-rbac-20260922` e a branch/tag do WIP `5ce84f2`.
5. Não fazer merge do WIP lateral. Não rebasar. Não usar `presenca/main` como destino.

---

## Respostas diretas da Fase 4

1. Branch mais completa: **`feat/auth-saas-rbac` (`9ac45d9`, conteúdo em `667fc40`)**.
2. `main` está atrás: **sim, 49–50 commits.**
3. `develop` está atrás: **sim, o mesmo tanto. É o mesmo commit de `main`.**
4. Commits importantes em `develop` ausentes do produto: **não.**
5. Commits importantes no produto ausentes de `develop`: **sim, a evolução inteira desde 23/07.**
6. Risco se `develop` for a base: **alto — perde Dashboard, Auth, RBAC, Facial de produto, aula, TRI pós-MVP e LXP.**
7. `feat/m2-enrollment-production`: conteúdo **já está** no produto. Branch ainda útil só como ponteiro do worktree `Presenca`.
8. `feat/painel-de-sentimentos`: conteúdo **já está** no produto.
9. `feat/sentimentos-v1`: conteúdo **já está** no produto.
10. `tri/congelado-baseline-validado`: **sim, preservar** como marco nomeado, mesmo sendo ancestral.
