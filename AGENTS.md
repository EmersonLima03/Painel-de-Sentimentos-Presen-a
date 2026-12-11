# Dulino Edge Vision: enroll (Presença)
Módulo de cadastro facial e visão edge para salas (YuNet/FaceNet), com dashboard e integração com o LXP/Supabase.

## Stack
- Python, FastAPI + Uvicorn, SQLAlchemy + Alembic, OpenCV/numpy (versões fixadas)
- Frontend em `frontend/` · Supabase

## Comandos
- Instalar: `pip install -r requirements.txt`
- Migrations: Alembic em `migrations/` · Testes: `pytest`
- Comando de boot: ver README e `scripts/`

## Estrutura
- `app/` API · `frontend/` · `migrations/` · `tests/` · `docker/` · `supabase/` · `docs/`

## Regras
- Não há `.env.example`: os nomes das variáveis estão no código. Nunca ler, exibir ou commitar valores de `.env`, chaves ou tokens.
- Operações destrutivas no banco (reset, drop, push/migrate em produção) e deploy: só com confirmação explícita.
- Dados biométricos são sensíveis (LGPD): nunca copiar imagens ou embeddings para fora do projeto nem para logs.
- **Produção = branch `main` deste repositório** (inclui cadastro facial, auth/RBAC, dashboard e as correções de visão de 2026-12-11). Não use `feat/m2-enrollment-production`: é uma linha paralela, não mesclada (conflitos em telas do frontend e no agregador).
- **Mini PC / teste multi-pessoa:** leia primeiro `docs/testes/teste_guiado/HANDOFF_MINI_PC.md` (estado, custo medido, comandos e plano de validação).
- **Câmera Intelbras do lab, rede e ajustes:** `docs/testes/teste_guiado/LAB_CAMERA_INTELBRAS.md`. Armadilhas que já custaram horas: o servidor **precisa** de `SIMULATION=0 REAL=1` (sem `.env` o padrão é detector falso, que nunca acha rosto); `ENABLE_DEBUG_SNAPSHOT=1` para o vídeo do `/debug/vision`; nunca dar 2º IP ao Wi-Fi (derruba o DHCP e a internet); esperar ~25 s entre parar e subir o servidor (sessões RTSP penduradas). Subir com `scripts/iniciar_lab.ps1`.
