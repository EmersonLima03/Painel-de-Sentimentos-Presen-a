# Relatório E2E — Validação autônoma Sentimentos / Presença

**Branch:** `feat/sentimentos-v1`  
**Data:** 2026-09-17  
**TRI gate:** `git diff app/vision config.tri.yaml` → **VAZIO**  
**Evidências:** `experiments/smoke_e2e_sentimentos/e2e_validation/`

## Tabela-resumo

| Área | Resultado | Evidência |
|------|-----------|-----------|
| Login | PASS | JWT API + UI Administração após login (`ui_results.json`, `03_disciplinas.png`) |
| Gestor | PASS | CRUD API + shell Administração UI |
| Professor | PASS | Sem Administração; tem Minhas turmas (`09_professor.png`); write 403 |
| Monitor | PASS | Sem Administração (`11_monitor.png`); write 403; read escola OK |
| Escola | PASS | PATCH schools API http=200; UI “Minha escola” (aba ≠ “Escola”) |
| Equipe | PASS | invite Edge Function http=200; aba Equipe UI |
| Turmas | FAIL | API create OK; UI create+reload não listou (`04_turmas.png` vazia) |
| Alunos | PASS | API + UI persistiu `UI Aluno c382f` |
| Matrículas | FAIL→parcial | Create API OK; status `withdrawn` inválido (P1); UI sem aba própria (dentro de Alunos) |
| Disciplinas | PASS | API + UI `UI Disc c382f` persistiu |
| Salas | PASS | API create 201 + aba Salas |
| Devices | PASS | PATCH room_id edge-demo-001 |
| Câmeras | PASS | API create 201; devices 0–2 readable |
| Dashboard | PASS* | Pedagogia OK sem YOLO/ByteTrack; *banner 500 quando backend cai |
| Câmera USB | PASS | `/cameras/devices` frame_ok; health `cameras_online` oscila 0/1 |
| TRI smoke B/D/E3… | LIMITAÇÃO | Sem execução física dos cenários; overlay `/debug/vision` acessível |
| Sync online | PASS | Reteste: session/event/snap no Supabase com mesmo ID (`sync_retest.json`) |
| Sync offline | PASS | Pending product lane mantido; retry após URL inválida |
| Restart | FAIL | Sessão `699f2395-…` → nova `b57f45a4-…` (`restart_results.json`) |
| Histórico | PASS | class_sessions list n≥5; UI Histórico |
| Relatório | PASS | snapshots sync OK; UI abriu detalhe |
| RLS | PASS | Escola B vazia/403; professor/monitor write 403 |
| Build | PASS | `npm run build` ✓; pytest 8+18 passed |
| TRI diff | PASS | vazio |

## CRÍTICOS (P0)

1. **Restart de servidor cria nova `session_id`** em vez de retomar a aula ativa.  
   - Evidência: `restart_results.json` (`same_session_preserved: false`).  
   - Impacto: histórico/outbox/aula “continua” quebram após crash/restart do Edge.

2. **Dashboard “Não foi possível atualizar” (HTTP 500)** quando o backend Edge está fora ou reiniciando.  
   - Evidência: `ui_results.json` console_errors; screenshots com banner vermelho.  
   - Não é TRI; é resiliência do produto ao Edge offline.

## IMPORTANTES (P1)

1. **Matrícula: UI/API usavam `withdrawn`/`inactive`, mas o check SQL só permite `active` \| `ended`.**  
   - Schema: `supabase/migrations/20260917153100_sentimentos_core_schema.sql`  
   - **Corrigido automaticamente** em `adminApi.ts` + `AdminShellView.tsx` → `ended`.

2. **Turmas na UI:** formulário “Adicionar” + reload não mostrou a turma (`04_turmas.png` vazia), embora API REST crie. Possível falha silenciosa de validação (série/turno) ou refresh.

3. **Aba “Matrículas”** não existe no admin shell — matrícula vive em Alunos. Smoke UI falhou ao procurar tab dedicada.

4. **Login UI:** screenshot inicial ficou em “Entrando…”; login eventualmente funcionou. Feedback de progresso/erro frágil.

## MELHORIAS (P2/P3)

- Banner de erro Edge permanece mesmo quando só o poll live falha (ruído no admin cloud).  
- “Escola” no menu principal ≠ “Minha escola” no admin — nomenclatura confusa.  
- Preview `:4173` depende do backend; preferir `npm run dev` (`5173`) com proxy Vite.  
- Favicon/cosméticos: não bloqueantes.  
- `cameras_online` oscila após restart (lock OpenCV / índice) — monitorar.

## LIMITAÇÕES DO AMBIENTE

- Cenários TRI B/D/E3/E4/P5/F/G/L **não executados com pessoa na câmera** nesta sessão.  
- Offline de rede foi **simulado** (URL ingest inválida + FailClient), não desligamento físico de NIC/firewall.  
- Playwright MCP não executou script com `require`/`import` no VM; UI E2E rodou via Playwright Python.

## O que foi corrigido automaticamente

- Status de matrícula na UI/API: `withdrawn` → `ended` (alinhado ao CHECK do Postgres).  
  Arquivos: `frontend/src/cloud/adminApi.ts`, `frontend/src/components/views/admin/AdminShellView.tsx`.

## O que NÃO foi alterado

- `app/vision/*`, `config.tri.yaml`, phone_yolo, FusionEngine, tracking, emoção, thresholds, `/debug/vision`, contratos da matriz TRI.  
- Nenhum commit criado nesta validação.

## Próximo passo recomendado

1. **Corrigir retomada de `session_id` no restart do Edge** (P0) — produto ao redor do TRI.  
2. Investigar create de Turmas na UI (validação/refresh).  
3. Reexecutar smoke Playwright com backend estável + pessoa na USB para TRI smoke mínimo.  
4. Commit separado só do fix de matrícula `ended`, se aprovado.
