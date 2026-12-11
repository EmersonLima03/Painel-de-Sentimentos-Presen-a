# Handoff para o Claude Code do mini PC (Beelink SER5)

Leia este arquivo primeiro. Ele resume o que foi feito e validado em 2026-12-11 num notebook, o que está
pendente e como medir no equipamento final. **Tudo que foi testado foi com 1 pessoa e 1 câmera.**

## 1. Objetivo

Rodar o sistema de visão (Presença / Dulino Edge Vision) numa sala de ~36 m² com 2 a 4 câmeras, vários alunos,
no mini PC **Beelink SER5 (Ryzen 5 5500U, 6C/12T, Radeon Vega 7, 16 GB, 500 GB, sem NVIDIA)**.
O notebook de teste tem i5-11300H 4C/8T + GTX 1650, 15,8 GB. O pipeline parece rodar só em CPU
(não achei uso explícito de CUDA/DirectML; **confirme**).

## 2. Qual branch usar

- **`main`** é a produção: contém o cadastro facial (enrollment), auth/RBAC, dashboard, o rodízio de expressão ("fairness N pessoas")
  e as correções de 2026-12-11. É o que `git clone` traz por padrão.
- `feat/m2-enrollment-production` é uma linha paralela **não mesclada** (tem telas LXP/relatório e scripts E2E que `main` não tem, mas
  conflita em 6 arquivos e não tem o cadastro/RBAC). Não use para o teste; reconciliar é tarefa à parte.
- O `.env` **não** está no repositório: crie o seu no mini PC (nomes das variáveis estão no código). Variáveis extras no `.env` não derrubam mais o boot.

**Antes de tudo:** os modelos e o `.env` não vêm no clone. Siga `MODELOS_E_AMBIENTE.md` (lista, SHA-256 e ordem de instalação).

## 3. O que foi corrigido e está validado (1 pessoa)

| Problema | Correção | Resultado |
|---|---|---|
| Expressão "inconclusive" com a pessoa parada (10,6% do tempo) | Ramo `resting` preserva amostras neutral/surprise; tolera neutra ≤3 s (`expression.inconclusive_hold_seconds`) | 0% |
| Sonolência "inconclusive" parado (8,8%) | Tolera EAR ambíguo com rosto de frente ≤3 s (`drowsiness.obs_invalid_hold_seconds`) | 0% |
| S8b guardar celular: 5,4 s, 25% | `phone.association_clear_hold_seconds` 2,0 → 1,0 | 1,95 s, 100% |
| S3 tirar mãos: 3,9 s | `face_occlusion.clear_hold_seconds` 4,0 → 2,0 | 3,87 s, **ainda reprovado** (ver baseline) |
| Custo do celular cresce 3N+1 inferências YOLO | `vision.phone_yolo.max_roi_persons_per_cycle` (0 = sem limite; sala usa 2, rodízio) | Só 1 pessoa testada: mede e ajusta |

Nunca segura expressão positiva/negativa: só neutra. Testes: `tests/test_oscilacao_parado_estavel.py`, `tests/test_phone_roi_cap.py`.

**Não altere** `_PHONE_DETECT_HOLD_SECONDS = 2.0`: está congelado por `tests/test_t5_official_config.py` (baseline LIVE 14/09).

## 4. Resultados de referência (1 pessoa)

Detalhes e tabelas completas em `BASELINE_SOLO_20261211.md`. Resumo: S0, S1, S4–S10, S8b e o E0 (60 s parado) aprovados;
S3 reprovado por desenho (retenção + reação humana); S2 não distinguível (só pulsos, sem detector de mãos).
Nitidez, iluminação e tamanho do rosto estavam bons; `overall_observability` 0,67–0,78.

## 5. Custo medido (notebook, 1 pessoa) e o que isso significa

`total_analytics` 78 ms/pessoa; **detector de celular 646 ms/ciclo**; person detector 128 ms (p95 528);
CPU do Python ~448% de 800% (56% do notebook com 1 pessoa!). No Ryzen 5500U (clock sustentado menor, TDP 10–25 W configurável)
espere custo **igual ou pior**. Qualquer extrapolação para N pessoas ou 2–4 câmeras é estimativa: **meça**.

## 6. Como rodar

> **ATENÇÃO (custou horas em 2026-12-11):** o clone **não traz `.env`** e o padrão do código é `SIMULATION=1` (detector e reconhecedor **falsos**:
> a pessoa aparece, mas o rosto nunca é observado e ninguém é reconhecido). Suba **sempre** com `SIMULATION=0 REAL=1` (o log deve mostrar
> `using_realtime_detector`, não `using_simulation_detector`). `scripts/boot_edge_m2.ps1` **não** define essas variáveis.
> Câmera Intelbras, rede, encode, medições e armadilhas: **`LAB_CAMERA_INTELBRAS.md`** (leia antes de ligar a câmera).

Atalho para o lab com câmera Intelbras (cria o ambiente certo, confere a câmera, espera as sessões RTSP):

```powershell
Copy-Item config.lab_local.yaml.example config.lab_local.yaml     # 1x; preencha a senha (NÃO commitar)
.\scripts\iniciar_lab.ps1 -Perfil sala                             # tri + classroom + câmera do lab
python scripts\lab_medir_60s.py                                    # 60 s: rosto, identificação, latência, desconexões
```

Manual: `SIMULATION=0 REAL=1 RUNTIME_MODE=rtsp ENABLE_DEBUG_SNAPSHOT=1 ENABLE_DEBUG_UI=1`, `PRESENCA_CONFIG_OVERLAY=config.tri.yaml,config.classroom.yaml,config.lab_local.yaml`,
página `http://127.0.0.1:8000/debug/vision`, snapshot `GET /api/v1/live/debug-snapshot`. Veja também `scripts/boot_edge_m2.ps1`.
Ajuste a câmera no `config.yaml` local (`cameras[].rtsp_url`) **ou** use o overlay `config.lab_local.yaml`; **não commite** a senha nem a troca de webcam.

Testes de unidade: `pytest tests` (esperado: ~374 verdes em `feat/auth-saas-rbac`, 384 em `feat/m2-enrollment-production`).
Se der `PermissionError` no pytest, use `--basetemp=<pasta nova>`.

Teste guiado por voz (Windows, SAPI pt-BR, só biblioteca padrão), a partir da raiz do repositório:

```powershell
python docs\testes\teste_guiado\rodar_teste_guiado.py --check
python docs\testes\teste_guiado\rodar_teste_guiado.py --fase solo
python docs\testes\teste_guiado\rodar_teste_guiado.py --fase solo --so S0,S1,S3     # S3 só vale depois do S1
python docs\testes\teste_guiado\rodar_teste_guiado.py --fase solo --so S0,S8,S8b    # S8b só vale depois do S8
python docs\testes\teste_guiado\rodar_teste_guiado.py --fase estab                  # 60 s parado
python docs\testes\teste_guiado\rodar_teste_guiado.py --fase multi                  # >= 2 pessoas
python docs\testes\teste_guiado\medir_carga.py --seg 60 --pessoas 1,2,3,5,10        # custo por etapa + CPU
```

O runner só grava estados (P1, P2…) em `resultados/`: nunca imagem, nome, `student_id` ou embedding.

## 7. Plano para o mini PC, nesta ordem

1. Instalar, rodar `pytest`, subir o servidor, rodar `--fase solo` e `--fase estab` e **comparar com o baseline** (mesmos números = ambiente ok).
2. `medir_carga.py` com 1 pessoa: compare com a seção 5. Se o ciclo de celular passar de ~1 s ou a CPU saturar, reduza antes de seguir
   (`max_roi_persons_per_cycle`, intervalo do YOLO, resolução, `yunet`/`max_faces`).
3. Rampa 1 → 2 → 3 → 5 pessoas (`docs/CHECKLIST_SALA_MULTI_PESSOA.md`), com `--fase multi`. Verifique: o rastreio mantém os IDs, a expressão
   por pessoa não oscila, o celular não pisca (rodízio com retenção 2 s) e a latência fica estável.
4. Só depois adicionar câmeras (1 → 2 → 4). **Não verificado:** se o mesmo aluno visto por duas câmeras é fundido numa identidade;
   sem isso, haverá duplicados. Cada câmera multiplica o custo.
5. Se faltar CPU: considerar GPU integrada via ONNX Runtime DirectML (não testado) ou menos FPS de análise por câmera.

## 8. Decisões abertas

- S3: relaxar o critério para 4 s ou manter a retenção de 2,0 s (retenção ≤1,0 s reabre oscilação de oclusão).
- S2: precisa de detector de mãos (hoje só pulsos).
- Rodízio de celular em sala cheia pode fazer o estado piscar: validar.
- Congelamentos de expressão (EX+/EX=) em `docs/`: rodar S6/S7 de novo após qualquer mudança de expressão.

## 9. Segurança e privacidade (obrigatório)

- Dados biométricos (imagens, embeddings) são sensíveis (LGPD): nunca copiar para fora do projeto nem para logs.
- Nunca ler, exibir ou commitar `.env`, chaves ou tokens. `scripts/_gen_smoke_secrets.py` contém um JWT `anon` do Supabase no código:
  trate como exposto e avalie rotacionar; não repita esse padrão.
- Deploy e operações destrutivas no banco só com confirmação explícita do dono.
