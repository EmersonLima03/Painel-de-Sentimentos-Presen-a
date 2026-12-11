# TRI Live Monitor (experimental · READ-ONLY)

Monitor local que **só lê** `GET /api/v1/live/debug-snapshot` do app Presença.

**Não altera** produto, banco, eventos, pipeline ou configs.

## Pré-requisito

App TRI rodando, por exemplo:

```powershell
$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"
$env:RUNTIME_MODE = "rtsp"
.\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Subir o monitor

```powershell
cd "C:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\Presenca"
.\venv\Scripts\python.exe experiments/tri_live_monitor/run.py
```

Abra: http://127.0.0.1:8766

Se houver `API_AUTH_TOKEN` no produto:

```powershell
$env:TRI_LIVE_API_TOKEN = "seu-token"
.\venv\Scripts\python.exe experiments/tri_live_monitor/run.py
```

## Modos

### Observação livre
Digite cenário → INICIAR OBSERVAÇÃO → FINALIZAR → export manual.

### Teste automático (recomendado ao vivo)
1. Clique **TESTE AUTOMÁTICO**
2. Escolha o roteiro (HEADDOWN, I perfil, C headset, …)
3. **INICIAR TESTE**
4. Countdown 5s → siga as instruções grandes na tela **sem digitar**
5. Termina sozinho e grava em `output/`:
   - `<cenario>_<timestamp>.json`
   - `<cenario>_<timestamp>.csv`
   - `<cenario>_<timestamp>_summary.md`

Roteiros: `scripts_roteiros.json` (só temporização visual experimental).
