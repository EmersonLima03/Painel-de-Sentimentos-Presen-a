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
- Existe uma cópia próxima em `../Presenca`: confirmar qual é a de produção antes de editar.
