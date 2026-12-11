# Relatório — E2E aula real (2026-09-28)

## 1. Ambiente

| Item | Valor |
|------|--------|
| Worktree | `_facial_enroll_prod` |
| Branch | `feat/auth-saas-rbac` |
| SHA | `9ac45d9` (`main`, `develop` e `origin/*` iguais) |
| Working tree | preservado. Sem commit, push, restore ou mudança de ponteiro |

O boot oficial rodou de novo na fase de restart e pode ter atualizado `frontend/tsconfig.tsbuildinfo`. Isso não foi commitado.

## 2. Runtime

Edge `127.0.0.1:8000`, M2 `127.0.0.1:8766` (somente loopback), tunnel `presenca-edge` → `http://127.0.0.1:8000`.

Após o restart: `/health` 200, `/m2/healthz` 200, HTTPS `/health` e `/m2/healthz` 200. `test_hooks=false`, `yunet_model_present=true`, `roster_source=supabase`, `public_base_configured=true`. Dashboard React, sem “Painel unificado”.

## 3. Auth/RBAC

Playwright em `https://presenca.sistemadulino.com.br/dashboard`. Login de `gestor.demo@sentimentos.test`. Administração, Alunos e Aulas abertos com a sessão do gestor.

## 4. Aluno

Nenhum aluno novo. Matrícula já existente:

| Campo | Valor |
|-------|--------|
| Nome | Emerson Lima |
| `student_id` (Supabase) | `60e71db8-c88b-4569-8fcd-4624f19a5ee9` |
| `edge_student_key` | `p01` |
| Ref. LXP | `ext-stu-001` |
| Turma | Turma Teste 1, matrícula `active` |
| Status na lista | Ativo |
| Embeddings | 4 no matcher, FAISS ativo. Biometria não foi alterada |

Fonte: roster enviado no `start-with-context` e tabela de matrículas da UI.

## 5. Aula

Não havia aula em 28/09. Foi criada **uma** pela UI.

| Campo | Valor |
|-------|--------|
| `lesson_occurrence_id` | `d63f6619-6220-47ef-81fe-f24f8a5d37b3` |
| `external_lesson_id` | `lesson-8b-math-50` |
| Turma | Turma Teste 1 |
| Disciplina | Metematica |
| Professor | Gestor Demo |
| Sala | Lab 7.0 |
| Horário | 10:49, 50 min |
| Mensagem da UI | “Aula planejada criada.” |

A aula de teste **não foi apagada**.

## 6. Câmera

`cam-web` (USB índice 2, já configurada). `cameras_online=1`. Detector `yunet`. Sem câmera falsa.

## 7. Facial

Durante a sessão formal: `present=1`, `visible=1`, `observable=1`, `inconclusive=0`. O evento LXP desta sessão leva `edge_student_key=p01` e `attendance=present` às 13:49:57 UTC. FaceNet + FAISS (`matcher_embeddings=4`).

Confidence numérico **desta janela formal** não ficou no log: o restart seguinte reescreveu `boot_edge_uvicorn.log`. Depois do restart, o mesmo aluno voltou com confidence 0,759 / 0,743 / 0,789 (limiar 0,70), `presence_match_found`, `cam-web`, 13:53:31–13:53:36 UTC.

## 8. TRI

Na sessão formal: `attention_index` 0,904 e depois 0,909. Cobertura na UI: “1 de 1 com leitura adequada”, 100%. `active_events=0`. `climate=null`. Não houve evento comportamental nesta janela. Janelas `climate_window` foram gravadas no outbox local, ainda `pending`.

## 9. Dashboard

Ao vivo, via HTTPS, mostrou “Turma Teste 1 · Metematica”, professor Gestor Demo, sala Lab 7.0, “AO VIVO”, presentes 1. Não mostrou “Nenhuma aula iniciada” junto da sessão formal. O título da API deixou de ser “Sessão automática”.

`session_id`: `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e`  
`POST /api/v1/sessions/start-with-context` → 200, `status=started`, `reopen=false`, `lesson_occurrence_id` preenchido.

## 10. Supabase A

Consulta direta em `class_sessions` (esta execução):

| Campo | Valor |
|-------|--------|
| id | `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e` |
| status | `ended` |
| title | Turma Teste 1 · Metematica |
| `lesson_occurrence_id` | `d63f6619-6220-47ef-81fe-f24f8a5d37b3` |
| `source_device_id` | `edge-001` |
| `school_id` | `aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1` |
| `class_group_id` | `bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbb1` |
| `ended_at` | 2026-09-28 13:50:10 UTC |

Outbox local: dois `class_session_upsert` desta sessão com `status=sent` (13:51:00 e 13:51:02). Um terceiro, no mesmo segundo do início, ficou `pending` com `last_error=Send failed`.

`session_events` desta sessão no Supabase A: **0**.  
`session_report_snapshots` desta sessão: **0**.  
`attendance_checkin` local desta sessão: ainda `pending`.  
`device_heartbeat` do worker: vários `pending`. `edge_devices.edge-demo-001` está `online`, `last_seen_at` 13:41:36 UTC (heartbeat anterior, não o upsert desta aula). O device da sessão é `edge-001`.

Há um desvio de relógio no registro cloud: `started_at` 16:49:56 e `ended_at` 13:50:10 no mesmo dia. O registro existe e está `ended`.

## 11. LXP B

Evento desta execução, não o de 22/09:

| Campo | Valor |
|-------|--------|
| `event_id` | `lxp-att:114fa8f8-bc8b-4f85-ac13-c445615eb855` |
| `occurred_at` | 2026-09-28T13:49:57Z |
| `sent_at` | 2026-09-28T13:50:51Z |
| aluno | `ext-stu-001` / `edge_student_key=p01` |
| aula | `lesson-8b-math-50` |
| sessão | `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e` |
| attendance | `present` |

Outbox LXP depois do envio: `pending=0`, `failed=0`, `sent=2` (um é o histórico de 22/09). O payload não contém embedding nem imagem.

## 12. Encerramento

UI “Encerrar aula ativa”. `current-context` ficou com `session_id=null`, `status=null`, `context=null`. SQLite local: sessão `ended` às 13:50:10. Supabase A: a mesma sessão `ended`. Não restou sessão ativa.

## 13. Restart

`scripts/boot_edge_m2.ps1` de novo. Edge, M2, React e HTTPS voltaram 200. FAISS voltou a `true` com 4 embeddings, sem recadastro. `p01` reconhecido de novo na USB, confidence cerca de 0,73–0,79, presença 1, atenção 0,906.

## 14. Testes automatizados

| Suíte | Resultado |
|-------|-----------|
| lesson, RBAC gate, sync, proxy, live, LXP, persistência | **45 passed** |
| enrollment identity, product, ops sync | **23 passed** |

Na validação anterior, dois testes do gate tinham retornado 200. Nesta execução os mesmos testes passaram. Classificação da falha antiga: **ambiente** (não reproduzida agora). Nenhuma falha nova.

## 15. Evidências

| Etapa | Fonte | ID / valor | Quando |
|-------|--------|------------|--------|
| Cache | `current-context.cache.count` | 1 | 13:49:56Z |
| Início | `start-with-context` 200 | sessão `dbc0d155-…` | 13:49:56Z |
| Presença | `live/status` kpis | present 1, attention 0,909 | 10:50 local |
| LXP | outbox `lxp_attendance_event` sent | `lxp-att:114fa8f8-…` | sent 13:50:51Z |
| Aula no A | `class_sessions` | mesma sessão, status ended | consulta após o envio |
| Pós-restart | log `presence_match_found` | p01, confidence 0,759 | 13:53:31Z |

## 16. Pendências

**Bloqueador para o veredito completo**

- `session_events` e `session_report_snapshots` desta sessão não chegaram ao Supabase A (contagem 0). O outbox local desses tipos segue `pending`, junto com um `attendance_checkin` da sessão.
- Há acúmulo antigo no outbox (cerca de 1883 `pending` e 979 `failed`), sobretudo janelas e snapshots. Não foi alterado código para drenar isso.

**Não bloqueador**

- `active_events` de comportamento = 0 nesta janela curta.
- `started_at` cloud em 16:49 e `ended_at` em 13:50.
- Device da aula é `edge-001`; `edge-demo-001` é outro código, visto por último às 13:41.
- Confidence da janela formal não sobreviveu ao restart do log.

**Pré-existente**

- Backlog de outbox e falhas `Max retries exceeded` de 23/09.

## 17. VEREDITO

`VALIDAÇÃO PARCIAL`

O caminho da aula na escola funcionou nesta execução: login, aluno `p01` já matriculado, uma aula criada pela UI, cache, início formal, câmera USB, presença, atenção, dashboard com a turma certa, encerramento, sessão `ended` no Supabase A, presença desta sessão enviada ao LXP sem biometria, restart e novo reconhecimento do mesmo rosto.

Não fecha o critério inteiro porque os eventos e os snapshots desta aula não estão no Supabase A.

Serviços deixados ligados: Edge, M2 e tunnel.
