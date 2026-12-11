# TRI — validação com vídeos manuais reais

Sandbox isolado. **Não altera** `app/`, configs nem cenários ✅.

## Uso

```powershell
cd "C:\Users\dulin\OneDrive\Documentos\Teste de monitoramento\Presenca"
$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"
.\venv\Scripts\python.exe experiments\tri_manual_videos\scripts\run_tri_pipeline_offline.py --video Iperfil.mp4 --sample-hz 2
.\venv\Scripts\python.exe experiments\tri_manual_videos\scripts\evaluate_tri_manual.py
```

Relatório: `output/RELATORIO_CONSOLIDADO.md`
