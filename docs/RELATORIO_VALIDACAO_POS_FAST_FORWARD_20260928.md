# Relatório — validação operacional pós fast-forward (2026-09-28)

**Tip Git conferido e não alterado:** `main` = `develop` = `feat/auth-saas-rbac` = `origin/*` = `9ac45d9`  
**Worktree operacional:** `_facial_enroll_prod` (sem checkout)  
**Working tree pré-existente:** preservado (`docs/RELATORIO_FINAL_ORGANIZACAO_GIT.md` e relatórios não commitados).

O boot oficial executou `npm run build` porque o `dist` estava mais velho que `frontend/src`. Isso marcou `frontend/tsconfig.tsbuildinfo` como modificado. Não houve commit, restore nem push.

---

## 1. Git

| Ref | SHA |
|-----|-----|
| main / origin/main | `9ac45d9` |
| develop / origin/develop | `9ac45d9` |
| feat/auth-saas-rbac / origin | `9ac45d9` |

Nenhum ponteiro foi movido nesta validação.

## 2. Runtime

Boot: `scripts/boot_edge_m2.ps1` na worktree do produto. Tunnel: `cloudflared` do Named Tunnel já existente `presenca-edge` (config não alterada).

| Serviço | Estado final |
|---------|----------------|
| Edge | ON em `127.0.0.1:8000` apenas |
| M2 | ON em `127.0.0.1:8766` apenas (não público) |
| Tunnel | ON. Ingress: `presenca.sistemadulino.com.br` → `http://127.0.0.1:8000`. Sem `:8766` |

M2 healthz: `test_hooks=false`, `yunet_model_present=true`, `roster_source=supabase`, `public_base_configured=true`.

Isolamento: com M2 parado, `/m2/healthz` = **503** e `/health` do Edge = **200**. M2 religado em seguida: **200**.

## 3. Dashboard

| Check | Resultado |
|-------|-----------|
| `/dashboard` local e HTTPS | 200, `#root`, assets, sem “Painel unificado” |
| `/gestor/` | 200 |
| `/debug/vision` local | 200 |
| Login Playwright | tela de login visível; sessão `gestor.demo@sentimentos.test` |
| Logout | volta à tela de login |
| RBAC na UI | gestor entra em Administração |

## 4. Facial

Câmera ativa no config (não alterado): `cam-web`, índice USB `"2"`, `enabled: true`.

| Elo | Observado |
|-----|-----------|
| `cameras_online` | 1 / 1 |
| Detector / embedder | `yunet` / `facenet` |
| FAISS | `true` |
| Embeddings no matcher | 4 |
| Identidade | `p01` Emerson Lima, `identity_state=face_confirmed` |
| Confidence (log) | 0,736 e depois 0,852 (limiar 0,70), evento `presence_match_found` |
| `edge_student_key` | não aparece como coluna em `students`. A identidade observada é `student_id=p01` |

Cadastro não foi criado, apagado nem resetado.

## 5. Aula

| Item | Observado |
|------|-----------|
| Aulas em 28/09/2026 | **nenhuma** na Administração. Botão “Iniciar aula” ausente |
| Cache do Edge | `count: 0` |
| Sessão ativa | `8d7ca4d2-…`, título **“Sessão automática”**, `lesson_context: null` |
| Aula formal (turma, disciplina, professor, sala, `lesson_occurrence_id`) | **não comprovada** |

Não foi criada aula nova. O problema antigo está visível agora: presença na sessão automática com a aula formal não iniciada. A UI de Ao vivo mostrou “Turma não configurada” e, ao mesmo tempo, Emerson presente.

## 6. TRI

Na sessão automática, com o operador diante da USB:

| Sinal | Valor |
|-------|--------|
| visible / present / observable | 1 / 1 / 1 |
| inconclusive | 0 |
| attention_index | 0,894 |
| UI | “Atenção: estável”, “1 de 1 com leitura adequada”, cobertura 100% |
| active_events / clima | 0 / null |
| Sinais comportamentais na UI | “Nenhum sinal que demande atenção agora” |

A cadeia parou antes da aula formal. TRI de atenção e presença existem. Eventos comportamentais desta janela não foram produzidos.

## 7. Supabase A

| Check | Resultado |
|-------|-----------|
| `supabase_enabled` | true |
| Heartbeat do script de ingest | HTTP 200 `inserted` (`smoke-heartbeat:1790602896`) |
| `401 invalid_or_revoked_token` no log do Edge | não encontrado |
| `device_id` do live status | `edge-001` (não `edge-demo-001`) |
| Sessão/eventos/snapshots desta aula formal | não há aula formal nesta execução |

## 8. LXP B

`/api/v1/homolog/lxp`:

- ambiente marcado como simulador, host `zasbmqwwkecmjbebejev`
- outbox agregado: `pending=0`, `sent=1`, `failed=0`
- o `sent` é de **2026-09-22** (`lesson-8b-math-50`, `ext-stu-001`)
- check-in de hoje (`p01`, sessão automática) está **pending**
- contexto LXP de hoje: escola, turma, disciplina e aula **null**

O envio válido de B não ocorreu para a presença de hoje. A lane de produto (heartbeat A) não foi misturada com biometria no painel LXP. Isolamento completo A/B desta aula formal não foi fechado, porque a aula formal não iniciou.

## 9. Playwright

Base: `https://presenca.sistemadulino.com.br`. Sem câmera falsa. A visão real entra pelo Edge (`cam-web`), não pelo `getUserMedia` do browser.

| Fluxo | Resultado |
|-------|-----------|
| Login, logout, React | OK |
| Cliques: Ao vivo, Relatórios, Escola, Histórico, Cadastro facial, LXP, Configurações | botões abriram |
| Admin: Minha escola, Equipe, Disciplinas, Turmas, Alunos, Aulas, Salas, Dispositivos, Câmeras | abas clicadas, sem criar cadastro |
| Iniciar aula | **falhou** — não há aula planejada hoje |
| Evidência visual | Ao vivo com Emerson presente; Administração em “Nenhuma aula” |

## 10. Testes automatizados

| Suíte | Resultado |
|-------|-----------|
| lesson context, sync lane, proxy, live, homolog LXP, persistência | 43 passed |
| enrollment identity / product / ops sync | 23 passed |
| `test_gate_rejects_without_token` | **failed** — recebeu 200, esperava 401 |
| `test_gate_rejects_professor_role` | **failed** — recebeu 200, esperava 403 |

Classificação das 2 falhas: **pré-existentes no tip `9ac45d9`** (teste unitário do gate, sem Supabase ao vivo). Não foram alteradas. Não bloqueiam o login do gestor na UI, mas o gate unitário não rejeitou como o teste pede.

## 11. Pendências

**Bloqueador para o veredito completo**

- Não existe aula planejada em 28/09. A sessão ativa é automática, sem `lesson_context`.
- Presença, TRI e LXP de hoje não estão amarrados a uma aula formal.
- O check-in LXP de hoje permanece pending.

**Não bloqueador**

- `frontend/tsconfig.tsbuildinfo` modificado pelo build do boot oficial. Sem commit.
- `device_id` ao vivo é `edge-001`; o heartbeat de homologação usa o dispositivo do script e inseriu com 200.
- Dois testes unitários do gate M2 falham com 200.

**Pré-existente**

- Sessão automática convivendo com presença sem aula formal.
- Último envio LXP `sent` é de 22/09, não desta execução.

## 12. Veredito

`VALIDAÇÃO PARCIAL`

Comprovado: Edge, M2, tunnel só na porta 8000, HTTPS, Dashboard React, login/logout do gestor, câmera USB `cam-web`, frames, YuNet, FaceNet, FAISS, identidade `p01`, presença 1, attention_index 0,894, ingest A sem 401, isolamento do M2 (503 e volta a 200).

Não comprovado: aula formal, `lesson_occurrence_id`, fim da sessão automática, eventos TRI comportamentais, snapshot/sessão desta aula no Supabase A, envio LXP B da presença de hoje.

Serviços deixados ligados: Edge, M2 e tunnel.
