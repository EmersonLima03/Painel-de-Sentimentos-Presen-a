# Backend de emoção — HSEmotion VGAF (default) + rollback FER+

**Status:** default oficial a partir de **2026-09-09**  
**Modelo:** `enet_b0_8_best_vgaf` (`hsemotion_enet_b0_8_best_vgaf`)  
**Alias de config:** `hsemotion_vgaf`

## Arquitetura

| Peça | Comportamento |
|------|----------------|
| Loop principal | **Não** roda inferência HSEmotion; só `maybe_submit` + lê cache |
| `AsyncEmotionWorker` | Thread dedicada; batch ≤5; cache por track |
| Cadência | ~**2,0 s** por track (`expression_hsemotion_interval_seconds`) |
| Anti-duplicata | `inflight` + `cache_stale` / round-robin |
| Mapping | happy→positive; neutral→neutral; sad/angry/fear/disgust→negative; surprise→inconclusive |
| Boosts | smile/frown **off** no path VGAF; permanecem no path FER+ (fallback) |

## Config ativa (TRI)

`config.tri.yaml`:

```yaml
expression:
  emotion_backend: hsemotion_vgaf
  hsemotion_interval_seconds: 2.0
  hsemotion_max_batch: 5
  provider: fer_onnx          # fallback
  fallback_chain: [fer_onnx]
```

Env equivalentes:

- `EXPRESSION_EMOTION_BACKEND=hsemotion_vgaf`
- `EXPRESSION_HSEMOTION_INTERVAL=2.0`

## Rollback simples para FER+

**Não remova código.** Basta forçar o backend:

PowerShell:

```powershell
$env:EXPRESSION_EMOTION_BACKEND = "fer_onnx"
$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"
```

Ou no YAML (overlay / `config.tri.yaml`):

```yaml
expression:
  emotion_backend: fer_onnx
```

Com `emotion_backend: fer_onnx`, o worker async **não** sobe; o path síncrono FER+ + smile/frown boosts do TRI permanece.

## Fallback automático (não silencioso)

Se HSEmotion falhar ao carregar (deps, pesos, health, exceção de init):

1. Log explícito: `hsemotion_vgaf_falling_back_fer_onnx` / `hsemotion_vgaf_init_failed_falling_back_fer`
2. Worker async **não** fica ativo
3. Sistema usa **FER+** (`fer_onnx`) quando disponível
4. Pipeline **não** derruba

Erros de batch em runtime são logados (`emotion_async_batch_failed`); o último cache bom é preservado — sem bloquear o loop.

## Dependências

- `hsemotion==0.3.0`, `timm==0.9.16` em `requirements.txt`
- **`numpy==1.26.4` (`numpy<2`)** — FaceNet/torch quebram com NumPy 2.x; não fazer upgrade amplo

## Performance conhecida

Medir com `experiments/hsemotion_pipeline_spike/scripts/bench_vgaf_integration_perf.py`.  
A taxa do scheduler **não** é FPS do pipeline real; reportar intervalo/aluno, fila e latência de emoção.

## Validação

```powershell
$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"
.\venv\Scripts\python.exe experiments/hsemotion_pipeline_spike/scripts/validate_vgaf_integration.py
.\venv\Scripts\python.exe experiments/hsemotion_pipeline_spike/scripts/bench_vgaf_integration_perf.py
.\venv\Scripts\python.exe -m pytest tests -q
```
