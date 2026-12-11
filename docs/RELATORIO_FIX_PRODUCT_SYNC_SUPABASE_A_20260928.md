# Correção do Product Sync — Supabase A — 2026-09-28

Veredito: `PRODUCT SYNC VALIDADO`

Git permanece em `9ac45d9` em `main`, `develop` e `feat/auth-saas-rbac`. Nenhum ponteiro foi movido. Nenhum registro do outbox foi apagado, truncado ou marcado manualmente como `sent`.

## 1. Causa raiz

Dois defeitos no caminho do outbox, demonstrados com payload real antes de alterar código.

1. `session_report_snapshot` e `session_event_upsert` gravavam `school_id` a partir de `CLOUD_SCHOOL_ID` (`22222222-2222-2222-2222-222222222222`). `class_session_upsert` já usava o `school_id` do `lesson_context` (`aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1`), que é a escola do dispositivo no ingest. O ingest responde `403` `school_mismatch` quando a escola do payload difere da escola do token.

2. O check-in de presença gravava só `attendance_checkin`. Esse tipo é telemetria local e o `ingest-events` responde `200` `ignored`. Não existia `session_event_upsert` da sessão formal, então `session_events` ficava em zero. Além disso, snapshots antigos com a escola `2222…` ocupavam o lote FIFO e atrasavam os registros novos.

## 2. Evidência antes

Sessão formal anterior `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e`, ocorrência `d63f6619-6220-47ef-81fe-f24f8a5d37b3`:

| destino | resultado |
|---|---|
| `class_sessions` no Supabase A | 1 linha, status `ended` |
| `session_events` | 0 |
| `session_report_snapshots` | 0 |
| outbox `class_session_upsert` | `sent` |
| outbox `session_report_snapshot` desta sessão | `pending`, retries 0 |
| outbox `session_event_upsert` desta sessão | 0 registros |
| outbox `attendance_checkin` | `pending` |

Contagem do outbox na abertura do diagnóstico:

| tipo | pending | failed | sent |
|---|---:|---:|---:|
| attendance_checkin | 5 | 0 | 0 |
| behavioral_event | 41 | 0 | 0 |
| class_session_upsert | 0 | 3 | 5 |
| climate_window | 656 | 0 | 0 |
| device_heartbeat | 14 | 0 | 6 |
| engagement_window | 961 | 0 | 0 |
| lxp_attendance_event | 0 | 0 | 2 |
| session_event_upsert | 0 | 68 | 29 |
| session_report_snapshot | 298 | 934 | 886 |

## 3. Registros analisados

Sessão `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e`, sem update no SQLite:

| id local | tipo | created_at | retries | status | school_id | device_id | last_error |
|---|---|---|---:|---|---|---|---|
| 3762 / `snap:dbc0d155-…:1790603397:0` | session_report_snapshot | 2026-09-28 13:49:57 | 0 | pending | `22222222-2222-2222-2222-222222222222` | edge-001 | vazio |
| 3760 / `114fa8f8-bc8b-4f85-ac13-c445615eb855` | attendance_checkin | 2026-09-28 13:49:57 | 0 | pending | `1` (escola local) | edge-001 | vazio |
| `session:dbc0d155-…:ended` | class_session_upsert | enviado | 0 | sent | `aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1` | edge-001 | vazio |

Não havia `session_event_upsert` com esse `session_id`.

## 4. Payload real

O snapshot pending trazia `session_id` `dbc0d155-10f4-4ccc-afbf-d51eec6cb63e`, `organization_id` `11111111-1111-1111-1111-111111111111`, `school_id` `2222…`, `source_device_id` `edge-001` e `report` preenchido.

O `class_session_upsert` já sent trazia o mesmo `session_id`, a mesma organização, `lesson_occurrence_id` `d63f6619-6220-47ef-81fe-f24f8a5d37b3` e `school_id` `aaaa…`.

A diferença objetiva é o `school_id`. Endpoint, autenticação, `device_id` e `session_id` eram os mesmos.

## 5. Resposta Supabase

Replay isolado do mesmo HTTP do `SupabaseClient`, sem alterar o outbox:

| payload | HTTP | body |
|---|---:|---|
| snapshot pending da sessão real | 403 | `{"ok":false,"status":"unauthorized","error":"school_mismatch"}` |
| attendance_checkin da sessão real | 200 | `{"ok":true,"status":"ignored","message":"event_type_not_handled_by_product_ingest"}` |

Endpoint: `https://rmiaadljzxyehwyuhhgd.supabase.co/functions/v1/ingest-events`. Autenticação: anon key no header e device token na query. O token foi aceito (não houve `401`).

O contrato atual de `ingest-events` grava `class_session_upsert`, `session_event_upsert`, `session_report_snapshot` e `device_heartbeat`. Os três primeiros exigem `school_id` igual à escola do dispositivo. `attendance_checkin` bruto não é gravado.

## 6. Correção

Classificação: bug do SyncWorker / da montagem do payload, não dado histórico sozinho. O snapshot novo da aula real já nascia com a escola errada.

Arquivos:

- `app/services/session_persistence.py` — snapshot e session event passam a usar `lesson_context.school_id` e `organization_id` da `ClassSession`, o mesmo tenant do `class_session_upsert`.
- `app/pipeline/presence.py` — depois do check-in já persistido, enfileira `session_event_upsert` com `event_type=attendance_checkin`. O check-in local continua na tabela. Não entra no lane product, porque o ingest o ignora e isso marcaria `sent` sem linha em `session_events`.
- `app/db/repo.py` e `app/sync/worker.py` — o lote product coloca na frente os payloads da escola do último `class_session_upsert` já `sent`. Os snapshots `2222…` permanecem `pending`. Não há delete nem update em massa.

Não houve mudança em facial, FAISS, M2, TRI, thresholds, LXP B, lesson start/end nem Auth/RBAC.

## 7. Testes

`tests/test_sync_worker_product_lane.py`:

- snapshot e session event usam a escola da aula, não o placeholder;
- 12 snapshots históricos com outra escola permanecem `pending` enquanto o evento e o snapshot novos vão a `sent`;
- `class_session_upsert` continua no lote product.

Suíte pedida no produto: 90 passed, 1 failed. O único fail é `tests/test_tri_pending_scenarios.py::test_transparent_bottle_wide_handheld_rejected` (`None` em vez de `bottle_like_wide_handheld`). O teste e o módulo TRI não foram alterados.

M2 (`identity`, `product`, `ops sync`): 23 passed.

## 8. Nova aula E2E

Três aulas pela UI em HTTPS, câmera USB, sem recadastro.

Aula de prova após o restart oficial:

- login do gestor
- Administração → Aulas → criar aula → enviar ao Edge → iniciar → Ao vivo → encerrar
- `external_lesson_id` `lesson-8b-math-50`
- presença 1, atenção 0,773, p01

Uma aula anterior com id `lesson-sync-fix-111157` também gravou sessão, evento e snapshots no Supabase A. O simulador LXP respondeu `404 lesson_not_found` para esse id, que não existe no catálogo B. O worker esgotou o retry e deixou esse único LXP como `failed`. O payload não foi reescrito.

## 9. session_id

`7cea6bae-b898-4899-941f-3f24c86ff496`

## 10. lesson_occurrence_id

`8565aae4-0dda-4ab0-adfb-e3bd82f22bed`

## 11. class_session

Existe no Supabase A.

| campo | valor |
|---|---|
| id | `7cea6bae-b898-4899-941f-3f24c86ff496` |
| status | `ended` |
| lesson_occurrence_id | `8565aae4-0dda-4ab0-adfb-e3bd82f22bed` |
| external_lesson_id | `lesson-8b-math-50` |
| school_id | `aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1` |
| started_at | `2026-09-28 17:20:30.44841+00` |
| ended_at | `2026-09-28 14:20:40.686542+00` |
| synced_at | `2026-09-28 14:21:15.204+00` |

Outbox local: `class_session_upsert` active e ended, ambos `sent` (`2026-09-28 14:21:14` e `14:21:16`).

O deslocamento de `started_at` para 17:20 enquanto `ended_at` fica em 14:20 já existia antes desta correção e não foi alterado.

## 12. session_events

Três linhas no Supabase A, todas com o mesmo `session_id`.

| id | event_type | opened_at | status | aluno | synced_at |
|---|---|---|---|---|---|
| `84983ff5-b266-4759-bae8-5abc07183d73` | attendance_checkin | `2026-09-28 14:20:35.034788+00` | open | p01 | `2026-09-28 14:21:17.051+00` |
| `999b450d-0ec9-4e71-97cc-dae8b06da8cb` | possible_phone_interaction | `2026-09-28 14:20:37.139634+00` | closed | p01 | `2026-09-28 14:21:21.281+00` |
| `b483a816-89d3-4aa5-bacd-05ef02a7e1ac` | face_occluded_persistent | `2026-09-28 14:21:15.291468+00` | closed | — | `2026-09-28 14:21:37.639+00` |

Outbox: os `session_event_upsert` correspondentes estão `sent`. O `attendance_checkin` local permanece `pending`, porque esse tipo não é o contrato do ingest.

## 13. Snapshots

Duas linhas em `session_report_snapshots` para `7cea6bae-b898-4899-941f-3f24c86ff496`, escola `aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaa1`. Outbox local: ambos `sent`.

| id | captured_at | is_final | synced_at |
|---|---|---|---|
| `97bdf4d4-367e-818c-a7d2-0751a9671e10` | `2026-09-28 14:20:30.615942+00` | false | `2026-09-28 14:21:23.127+00` |
| `28c384ea-2f75-f296-87d3-023421a14659` | `2026-09-28 14:20:40.69266+00` | true | `2026-09-28 14:21:39.143+00` |

Sessão imediatamente anterior, também no A:

| id | session_id | captured_at | is_final | synced_at |
|---|---|---|---|---|
| `7f1cd497-e44d-f457-1bc8-df3c1de0e6e1` | `6e103573-f5e2-4ffe-bbca-691358873cb7` | `2026-09-28 14:15:21.158652+00` | false | `2026-09-28 14:15:54.02+00` |
| `88df5cb7-8650-c6ad-fbc9-e2f6c50dbcde` | `6e103573-f5e2-4ffe-bbca-691358873cb7` | `2026-09-28 14:15:30.69188+00` | true | `2026-09-28 14:15:55.682+00` |

Ocorrência dessa sessão: `f44de16f-34ef-4e7d-be2a-05948e9e5656`. Evento de presença: `06328df6-9f8d-40e7-9db5-a4a5257880c3`, `attendance_checkin`, p01, `synced_at` `2026-09-28 14:15:52.646+00`.

## 14. Attendance

No Supabase A a presença desta execução é a linha `84983ff5-b266-4759-bae8-5abc07183d73`, `event_type=attendance_checkin`, aluno de borda `p01`, mesma sessão e mesma ocorrência.

O registro local `attendance_checkin` continua `pending`. Enviá-lo ao ingest atual devolveria `ignored` e o cliente o marcaria como sucesso sem gravar presença. Isso não foi feito.

## 15. LXP

Evento da aula de prova:

| campo | valor |
|---|---|
| event_id | `lxp-att:84983ff5-b266-4759-bae8-5abc07183d73` |
| outbox | `sent` em `2026-09-28 14:21:12` |
| recibo B | `http_status` 200, `result_status` `inserted` |
| received_at | `2026-09-28 14:21:12.099116+00` |
| external_lesson_id | `lesson-8b-math-50` |
| external_student_id | `ext-stu-001` |
| edge_student_key | `p01` |
| attendance_id | `9ba25bae-ccb7-4e75-80b7-693b3eb4ad36` |

O payload não contém embedding, imagem, template facial nem biometria.

A lane LXP inteira não está com failed = 0: existe 1 `failed` (`lxp-att:c0468a84-57c8-4b7e-b1db-193e7242ad30`, aula `lesson-sync-fix-111157`, `lesson_not_found`). Permanece no outbox. Não foi apagado.

## 16. TRI

Antes da correção, nesta base: `behavioral_events` 41, `climate_window` 689, `engagement_window` 961. Na aula curta anterior, `active_events` era 0.

Depois, sem mudar threshold nem modelo: `behavioral_events` 43, `climate_window` 729, `engagement_window` acima de 1044. Na aula pós-restart o Supabase A recebeu `possible_phone_interaction` e `face_occluded_persistent` da mesma sessão. O índice de atenção na UI foi 0,773, com presença 1.

## 17. Backlog antigo

Não houve purge. Classificação depois que a aula nova já estava no Supabase A:

| grupo | quantidade aproximada | classe | motivo |
|---|---:|---|---|
| `session_report_snapshot` failed até 2026-09-23 | 972 | ERRO PERMANENTE | `Max retries exceeded`; mesma escola rejeitada pelo ingest |
| `session_report_snapshot` pending com escola `2222…` | 324 no fim da missão, incluindo geração contínua fora de aula formal | INVÁLIDO | `school_mismatch` se reenviados como estão. Não são reprocessáveis sem outro `school_id`, e o payload histórico não foi reescrito |
| `session_event_upsert` failed em 2026-09-22 | 68 | ERRO PERMANENTE | `Max retries exceeded` |
| `climate_window`, `engagement_window`, `behavioral_event`, `attendance_checkin` pending | milhar | telemetria local | o contrato não os envia ao ingest A |
| `device_heartbeat` pending | 15 | separado | não bloqueia mais a sessão formal cuja escola já foi aceita |
| LXP `lesson-sync-fix-111157` | 1 failed | ERRO PERMANENTE | `lesson_not_found` no simulador |

Nenhum mecanismo reprocessou o backlog. Limpeza fica para outra missão.

## 18. Riscos

Snapshots gerados sem `lesson_context` continuam saindo com `CLOUD_SCHOOL_ID` `2222…` e ficam `pending`. A aula formal não depende mais deles.

`started_at` da `class_sessions` segue com o deslocamento de fuso já observado.

O teste da garrafa transparente no TRI falha neste ambiente e não foi ajustado.

## 19. Pendências

- Não reescrever nem apagar o backlog `2222…`.
- Não tratar `attendance_checkin` local como `sent`.
- O LXP `failed` do id fora do catálogo permanece documentado.
- `CLOUD_SCHOOL_ID` do ambiente continua `2222…`. A aula formal não usa mais esse valor. Sessão sem contexto ainda usa.

## 20. Veredito

`PRODUCT SYNC VALIDADO`

A aula `7cea6bae-b898-4899-941f-3f24c86ff496` / ocorrência `8565aae4-0dda-4ab0-adfb-e3bd82f22bed` está no Supabase A com `class_sessions.status=ended`, `session_events` (incluindo `attendance_checkin` de p01), `session_report_snapshots` e o recibo LXP `inserted`. Facial reconheceu p01 após o restart (confiança 0,851, limiar 0,70, FAISS verdadeiro, 4 embeddings). Presença na UI = 1. TRI continuou produzindo eventos. Edge, M2 e HTTPS permaneceram no ar ao final.

Restart oficial depois da correção: Edge 200, M2 200, HTTPS 200, FAISS true, câmera 1, p01 reconhecido sem recadastro.
