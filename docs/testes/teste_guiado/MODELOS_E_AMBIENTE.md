# Modelos e ambiente (o que o `git clone` NÃO traz)

`data/**` e `*.onnx` estão no `.gitignore`: **os modelos não vêm no clone**, nem o banco local (`data/dulino_edge.db`, que guarda
cadastro e dados biométricos — nunca versionar nem copiar para fora). No mini PC é preciso obter os modelos antes de subir o servidor.
Sem eles, `pytest` falha só em `tests/test_fer_onnx.py::test_tri_model_file_must_exist` (esperado) e as funções de visão ficam indisponíveis.

## Arquivos exigidos (SHA-256 dos arquivos usados nos testes de 2026-12-11)

| Arquivo | Tamanho (bytes) | SHA-256 (16 primeiros) | Origem provável (verificar) |
|---|---|---|---|
| `data/models/emotion-ferplus-8.onnx` | 35 040 571 | `a2a2ba6a335a3b29` | ONNX Model Zoo, `emotion_ferplus` |
| `data/models/yolov8n.pt` | 6 549 796 | `f59b3d833e2ff32e` | Ultralytics (baixa sozinho se ausente e houver internet) |
| `data/mediapipe_models/face_landmarker.task` | 3 758 596 | `64184e229b263107` | MediaPipe Models (Google) |
| `data/mediapipe_models/pose_landmarker_lite.task` | 5 777 746 | `59929e1d1ee95287` | MediaPipe Models (Google) |
| `data/opencv_models/face_detection_yunet_2023mar.onnx` | 232 589 | `8f2383e4dd3cfbb4` | OpenCV Zoo (`scripts/download_models.py` baixa) |

`scripts/download_models.py` baixa só parte (YuNet e FER legado). Os demais: copie do notebook (pen drive, rede local) ou baixe das
fontes oficiais e **confira o SHA-256** acima (`Get-FileHash <arquivo> -Algorithm SHA256`). Detalhes em `docs/OPERATIONS.md`.
Não confirmei de onde vem o modelo de embedding facial do cadastro (`app/vision/embedder.py`); verifique antes de testar o cadastro.

## Ambiente usado nos testes

Python 3.12.9, Windows 11. Pacotes principais: fastapi 0.165.2, uvicorn 0.40.0, mediapipe 0.10.33, onnxruntime 1.29.0,
ultralytics 8.4.146, torch 2.2.2, numpy 1.26.4, opencv-python 5.0.0.93. Instalar com `pip install -r requirements.txt`.

## Ordem sugerida no mini PC

1. `git clone` (branch `main`), criar venv, `pip install -r requirements.txt`.
2. Obter os 5 modelos acima e conferir o SHA-256.
3. Criar o `.env` local (nomes das variáveis estão no código; **nunca** commitar).
4. `pytest tests` → esperado: tudo verde (a falha do modelo some quando `emotion-ferplus-8.onnx` existe).
5. Ajustar a câmera em `config.yaml` (`cameras[].rtsp_url`) **sem commitar**; subir com `scripts/boot_edge_m2.ps1` e seguir o `HANDOFF_MINI_PC.md`.
