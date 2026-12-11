# Presença
Produto Presença: visão edge para presença em sala + dashboard React via WebSocket. Muito próximo de `../_facial_enroll_prod`.

## Stack
- Python, FastAPI, visão computacional, Supabase · Dashboard React

## Comandos
- Instalar: `pip install -r requirements.txt` · Testes: `pytest`
- Boot e dashboard: ver README

## Regras
- Não há `.env.example`: os nomes das variáveis estão no código. Nunca ler, exibir ou commitar valores de `.env`, chaves ou tokens.
- Operações destrutivas no banco (reset, drop, push/migrate em produção) e deploy: só com confirmação explícita.
- Dados biométricos são sensíveis (LGPD): nunca copiar imagens ou embeddings para fora do projeto nem para logs.
- Confirmar se esta pasta ou `../_facial_enroll_prod` é a de produção antes de editar.
