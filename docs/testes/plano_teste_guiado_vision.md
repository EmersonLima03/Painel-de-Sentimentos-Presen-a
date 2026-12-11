# Plano — Teste guiado por voz do `/debug/vision`

**Status:** organizado, aguardando go para iniciar.
**Alvo:** `http://127.0.0.1:8000/debug/vision` (servido por `_facial_enroll_prod/app/main.py:271`).
**Escopo:** medir reação do sistema a instruções faladas, em tempo real, para **uma pessoa** e para **várias pessoas**.

---

## 1. Decisões já tomadas

| Tema | Decisão | Motivo |
|---|---|---|
| Voz | **Windows (SAPI)**, offline, via PowerShell `System.Speech` | Sem custo, sem internet, sem dependência nova |
| Registro | **Log estruturado por instante**, sem gravar tela | Tela expõe rosto e dados biométricos (LGPD, regra do AGENTS.md) |
| Imagens/embeddings | **Não salvar** em nenhum lugar fora do projeto, nem em log | Regra do AGENTS.md |
| Critério de sucesso | Por **pessoa**, não global | Requisito de múltiplas pessoas |

## 2. Pendências (não bloqueiam o início do teste)

- **Cópia de produção** (`_facial_enroll_prod` ou `Presenca`): não definida. O teste **não edita código**, então pode começar. Correções só serão feitas depois de confirmar a cópia.
- **Detector de celular:** não verificado. Se não existir, o cenário "celular" vira `NAO_IMPLEMENTADO`.
- **Pessoas adicionais:** você está sozinho. A fase multi-pessoa fica **pendente** até haver pelo menos 2 pessoas voluntárias que consintam em aparecer na câmera. Ver seção 5.

## 3. Pré-requisitos antes de iniciar

- [ ] Servidor em execução em `127.0.0.1:8000` (você inicia; eu não subo o servidor).
- [ ] Webcam USB ativa e com enquadramento de rosto + mãos visíveis.
- [ ] Página `/debug/vision` aberta no navegador e visível.
- [ ] Um terminal visível para acompanhar o cronômetro.
- [ ] Volume do sistema audível.

## 4. Roteiro — fase solo (1 pessoa)

Cada cenário: **voz fala a instrução → aguarda 2 s → mantém por X s → voz fala "pode voltar ao normal" → 3 s de respiro.**

| ID | Voz diz | Mantém (s) | Esperado | Módulo suspeito |
|---|---|---|---|---|
| S0 | "Olhe para a câmera, cara normal" | 8 | Rosto detectado, expressão neutra | base |
| S1 | "Uma mão no rosto" | 8 | Oclusão parcial | `quality.py` |
| S2 | "Duas mãos no rosto" | 8 | Oclusão total, sem identificação | `quality.py` |
| S3 | "Tire as mãos" | 6 | Rosto visível novamente | `quality.py` |
| S4 | "Feche os olhos" | 8 | Olhos fechados | `attention_drowsiness.py` |
| S5 | "Abra os olhos" | 6 | Olhos abertos | `attention_drowsiness.py` |
| S6 | "Sorria" | 8 | Expressão positiva | `fer_onnx_provider.py` |
| S7 | "Volte ao normal" | 6 | Expressão neutra | `fer_onnx_provider.py` |
| S8 | "Mexa no celular" | 8 | Distraído / celular (se existir) | a verificar |
| S9 | "Cabeça baixa" | 8 | Pose de cabeça baixa | `pose_minimal.py` |
| S10 | "Levante a cabeça" | 6 | Pose normal | `pose_minimal.py` |

Duração estimada: ~3 minutos.

## 5. Roteiro — fase multi-pessoa (≥ 2 pessoas, pendente)

Cada instrução é dirigida a uma pessoa pelo nome ou posição ("Pessoa 1", "Pessoa 2"). Estados são avaliados **separadamente** por pessoa.

| ID | Voz diz | Esperado |
|---|---|---|
| M0 | "Todos olhem para a câmera" | Cada rosto recebe um ID distinto, sem troca de identidade |
| M1 | "Pessoa 1, uma mão no rosto. Pessoa 2, nada" | Pessoa 1 com oclusão; Pessoa 2 **continua normal** |
| M2 | "Pessoa 1, feche os olhos. Pessoa 2, sorria" | Estados independentes: 1 olhos fechados, 2 positiva |
| M3 | "Pessoa 1 sai do quadro por 5 segundos e volta" | ID da Pessoa 2 **preservado**; Pessoa 1 é reassociada |
| M4 | "Todos cabeça baixa" | Pose baixa para ambos, sem confundir os dois |

**Ponto crítico:** em M1, se o sistema marcar a Pessoa 2 como oclusa ou ausente, é **falha**, mesmo que a Pessoa 1 esteja certa.

## 6. Critérios de aceite (proposta — confirmar)

| Métrica | Limite |
|---|---|
| Latência da reação após a instrução | ≤ 3 s |
| Estado mantido durante a janela de manutenção | ≥ 80% do tempo |
| Falsos positivos em fases neutras | < 10% |
| Troca de identidade entre pessoas (M0–M4) | 0 casos |
| Pessoa não envolvida afetada (M1–M2) | 0 casos |
| Cenário sem detector implementado | Marcado `NAO_IMPLEMENTADO`, não reprovado |

Um cenário reprovado não é "aprovado com ressalva": é relatado com o log que o comprova.

## 7. Formato do log (por instante, sem imagens)

```
t_ms | instrucao_id | pessoa_id | face_detectada | ear_olhos | expressao | pose | oclusao | objeto | estado_esperado | estado_observado | ok
```

- Um arquivo por sessão, em `resultados/` dentro desta pasta.
- Nada de imagem, embedding ou nome real no log: `pessoa_id` é apenas `P1`, `P2`.

## 8. Como executar (quando você autorizar)

1. Confirmar pré-requisitos (seção 3).
2. Eu escrevo o runner: lê o roteiro, fala com `System.Speech`, consulta `/api/v1/live/debug-snapshot` a cada ~250 ms e grava o log.
3. Você executa a fase solo (seção 4) — ~3 min.
4. Eu analiso o log e reporto por cenário, com os trechos que comprovam cada resultado.
5. Fase multi-pessoa (seção 5) só quando houver pessoas disponíveis.
6. Correções só após você confirmar a cópia de produção.

## 9. Limites do teste solo

- Com uma pessoa, valido **apenas** a fase solo. Não há como afirmar nada sobre múltiplas pessoas sem elas na câmera.
- Usar fotos ou vídeos de **terceiros** para simular outras pessoas exige consentimento dessas pessoas. Não faço isso sem autorização explícita.
- Uma alternativa, se não houver voluntários: pessoa de apoio, com consentimento, em outro dia.

## 10. Ponto de partida

Quando você disser "iniciar", eu começo pelo passo 2 (runner) e depois pedimos o passo 3 (você executa a fase solo).
