# Checklist — sala multi-pessoa (rampa 1 → 3 → 5 → 10)

## Boot (sala)

Na pasta `_facial_enroll_prod`:

```powershell
# Default do boot_edge_m2.ps1 já usa TRI + classroom:
# PRESENCA_CONFIG_OVERLAY=config.tri.yaml,config.classroom.yaml
.\scripts\boot_edge_m2.ps1
```

- **Sala N pessoas:** overlay composto (acima) — `single_subject_mode=false`, batch expressão 10.
- **Lab 1 pessoa (baseline TRI):**  
  `$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"` e reinicie o Edge.

Dashboard: `/dashboard` → aba **Sala ao vivo** (vídeo + grade). Painel pedagógico: **Ao vivo** / **Relatórios**.

## Antes do grupo

1. Cadastre cada aluno no **Cadastro facial** (um rosto por captura).
2. Confirme USB (`cam-web`) e luz boa; grupo **perto**, rostos de tamanho parecido.
3. Inicie a aula em Administração (professor/gestor) se for usar relatório/LXP.

## Rampa de validação

| Degrau | O que passar |
|--------|----------------|
| **1p regressão** | Checklist curto TRI: EX+/EX=, celular, olhos — pessoa certa, sem regressão |
| **N=3** | 3 nomes na Sala ao vivo; 1 faz gesto, 2 neutros — sinal no nome certo |
| **N=5** | Idem; observar atraso de expressão / celular cruzado |
| **N=10** | Todos nomeados; gestos em 2–3 pessoas; Relatório → Por aluno lista os 10 |

## Critérios de falha

- Só 1 rosto “grande” reconhecido com o grupo inteiro → overlay classroom não carregou (`single_subject` ainda true).
- Celular da pessoa A abre evento na B → anotar e não tratar como TRI unitário.
- Expressão “congelada” em metade do grupo → CPU; manter rampa e cadência.

## LXP simulado

Com `MODULE_LXP_MODE=simulator` + URL/tokens do Simulator, validar Homologação LXP após presença dos alunos com `external_ref` no catálogo.
