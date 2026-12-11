# Runbook — Boot Edge para piloto controlado (MVP)

**Escopo:** operação do Edge com overlay TRI + LXP Attendance Simulator.  
**Proibido:** alterar `app/vision/**`, `config.tri.yaml`, thresholds, ou conectar LXP de produção.

| Projeto | Ref | Uso |
|---------|-----|-----|
| Sentimentos | `rmiaadljzxyehwyuhhgd` | produto |
| LXP Attendance Simulator | `zasbmqwwkecmjbebejev` | única chamada homologada |
| LXP produção / sde.sistemadulino.com.br | — | **PROIBIDO** |

Escola piloto (não misturar com Demo/E2E):

| Campo | Valor |
|-------|-------|
| school_id | `44444444-4444-4444-4444-444444444444` |
| nome | Escola Piloto MVP |
| mapa homolog | `p01→ext-stu-001`, `p02→ext-stu-002`, `p03→ext-stu-003` |
| aula externa | `lesson-8b-math-50` (Simulator) |

---

## 1. Como iniciar o Edge (perfil piloto)

Na pasta do repositório `Presenca`, PowerShell:

```powershell
.\scripts\boot_edge_piloto.ps1
```

O script define (sem gravar secrets no Git):

- `PRESENCA_CONFIG_OVERLAY=config.tri.yaml`
- `RUNTIME_MODE` conforme ambiente (USB/local → valor do `.env` / script)
- `MODULE_LXP_MODE=simulator`
- `LXP_SIM_ATTENDANCE_URL=https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events`
- `CLOUD_SCHOOL_ID=44444444-4444-4444-4444-444444444444` (tenant piloto)
- `CLOUD_ORGANIZATION_ID=11111111-1111-1111-1111-111111111111`

Tokens (`LXP_SIM_INTEGRATION_TOKEN`, `LXP_SIM_ANON_KEY`, `API_TOKEN`, etc.) devem existir apenas no `.env` local (não commitado).

Alternativa manual (mesmas variáveis) e depois:

```powershell
.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

---

## 2. Confirmar overlay TRI ativo

1. `config.tri.yaml` **não** deve ser editado.
2. No processo, a emoção contratual é `fer_onnx` (não VGAF do `config.yaml` base).
3. Checagens:
   - Log de boot: provider/expression coerente com TRI (`fer_onnx`).
   - `git diff -- app/vision config.tri.yaml` → **vazio**.
   - `phone_yolo.conf_threshold` no overlay = **0.30**.

Se o Edge subir **sem** `PRESENCA_CONFIG_OVERLAY`, o `config.yaml` local (VGAF / lab) prevalece → **modo errado** para piloto TRI.

---

## 3. Confirmar LXP Simulator ativo

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/api/v1/live/status).modules.lxp
# esperado: "simulator"
```

Também:

- URL aponta só para `zasbmqwwkecmjbebejev` (nunca LXP produção).
- `MODULE_LXP_MODE=simulator` no processo (o boot reaplica o env **depois** do YAML; `config.yaml` tem `modules.lxp: disabled` por default de lab).
- Sem `MODULE_LXP_MODE` no ambiente, o YAML vence e a chamada **não** dispara.

---

## 4. Confirmar câmera online

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/health).cameras_online
# esperado: >= 1
```

---

## 5. Confirmar SyncWorker

```powershell
(Invoke-RestMethod http://127.0.0.1:8000/health)
# supabase_enabled: true
```

Outbox (SQLite `events`): tipos `lxp_attendance_event` devem ir a `sent` após check-in.  
Backlog enorme de telemetria (`engagement_window` pending) **não** bloqueia a lane LXP/product se a priorização estiver ativa — ainda assim monitore `lxp_attendance_event`.

---

## 6. Sinais de modo errado

| Sintoma | Interpretação |
|---------|----------------|
| `modules.lxp` = `disabled` | Chamada Simulator não dispara |
| Overlay ausente + emoção VGAF | Fora do contrato TRI |
| `CLOUD_SCHOOL_ID` ainda Demo (`2222…`) | Sessões caem no tenant de lab |
| Aluno cloud sem `edge_student_key`/`external_ref` | Roster/mapa vazio; LXP pode usar só fallback lab |
| URL LXP ≠ `zasbmqwwkecmjbebejev` | **PARE** — risco de produção |

---

## 7. Fluxo mínimo de aula piloto

1. Gestor/professor na **Escola Piloto MVP**.
2. Iniciar ocorrência com `external_lesson_id=lesson-8b-math-50`.
3. Pessoa com template Edge `p01` (homolog) na câmera.
4. Esperar `attendance_checkin` → `lxp_attendance_event` → Simulator `attendance_records`.
5. Encerrar aula → Histórico/relatório.

Identidade de teste na câmera **não** é aluno de produção — apenas homologação `p01`↔`ext-stu-001`.
