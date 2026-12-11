# Lab: câmera Intelbras VIP-5440-IA, rede, ajustes e armadilhas (2026-12-11)

Registro completo do que foi montado, medido e corrigido ao ligar a câmera Intelbras do lab ao sistema. Leia **antes** de ligar
qualquer câmera no mini PC: a maior parte do tempo perdido em 2026-12-11 foi com itens que estão aqui, na seção 1.
Complementa `HANDOFF_MINI_PC.md` (estado do produto e plano de validação) e `MODELOS_E_AMBIENTE.md` (o que o clone não traz).

> **Segredos:** a senha da câmera **não está no git e não deve entrar**. Ela fica só em `config.lab_local.yaml` (no `.gitignore`).
> Este documento usa `<SENHA>` onde ela apareceria.

## 1. Checklist: o que precisa ser verdade para funcionar (leia isto primeiro)

| # | Item | Por quê / sintoma se faltar |
|---|---|---|
| 1 | Subir com **`SIMULATION=0` e `REAL=1`** | O padrão do código é `simulation=True`. O clone **não traz `.env`**; sem as variáveis o servidor usa `SimulationDetector` e `SimulationEmbedder` (falsos): **nunca acha rosto, nunca reconhece ninguém**, mas a pessoa/corpo é detectada e tudo "parece" funcionar. Foi a causa raiz de horas de investigação. O log tem de mostrar `using_realtime_detector` (yunet) e `embedder_initialized type=facenet`. Se aparecer `using_simulation_detector`, parou aí. |
| 2 | `ENABLE_DEBUG_SNAPSHOT=1` (e `ENABLE_DEBUG_UI=1`) | Sem isso `/debug/mjpeg` responde **404** (`Debug snapshot disabled`) e o painel `/debug/vision` fica sem imagem. |
| 3 | PC alcança `192.168.100.133` **sem derrubar o DHCP do Wi-Fi** | Ver seção 3. Dar 2º IP ao Wi-Fi derruba a internet IPv4. Use o adaptador Ethernet com IP fixo. |
| 4 | `config.lab_local.yaml` criado a partir do `.example` | A URL RTSP com a senha não vem no clone. |
| 5 | Câmera com stream principal em **H.264, 1280×720, 15 fps** (ou o que a seção 6 recomendar) | O padrão de fábrica (H.265 2688×1520 30 fps) saturou a CPU do notebook e o RTSP caía. |
| 6 | Esperar **~25 s** entre parar e subir o servidor | `Stop-Process -Force` deixa sessões RTSP penduradas na câmera; a subida seguinte falha por minutos. |
| 7 | Banco local com pelo menos 1 aluno cadastrado | `data/dulino_edge.db` **não vem no clone** (biometria). Sem cadastro, ninguém é reconhecido (nome vazio, "Pessoa não identificada"). |
| 8 | Modelos em `data/**` e pesos do FaceNet | Ver `MODELOS_E_AMBIENTE.md` e a seção 8 deste arquivo. |

Atalho: `scripts/iniciar_lab.ps1` faz 1, 2, 6 e valida a câmera (ver seção 5).

## 2. Topologia de rede do lab

```
[cabo da secretaria / roteador 192.168.18.1]
        |
  [switch PoE do lab] ---- camera Intelbras VIP-5440-IA  (192.168.100.133)
        |
  [access point TP-Link]  ~~ Wi-Fi "Lab 7.0 7" ~~  PC de teste (Wi-Fi 192.168.18.7, DHCP)
        |
  porta Ethernet do PC (quando ligada ao switch: DHCP 192.168.18.x; no lab usamos IP fixo 192.168.100.10)
```

- A LAN do roteador/AP é `192.168.18.0/24` (gateway `192.168.18.1`, DHCP). O PC pelo Wi-Fi fica em `192.168.18.x` e **tem internet por aqui**.
- A câmera está em **outra sub-rede**, `192.168.100.0/24` (IP estático; **não** pega DHCP). O MAC dela é `98:2a:0a:46:40:18`
  (útil para achá-la na tabela ARP: `arp -a | findstr 98-2a-0a`).
- O switch PoE, o AP e o Ethernet do PC estão no **mesmo domínio de camada 2**: o PC vê o MAC da câmera mesmo estando em outra
  sub-rede IP, mas **não roteia** até ela. Daí o "ping não responde" apesar de o ARP resolver.
- Outros equipamentos vistos em `192.168.18.x` que **não** são a nossa câmera: `.134` é uma câmera **Hikvision** (o login `/doc/page/login.asp`
  também é padrão Hikvision: não use esse caminho para identificar a marca), `.249` é TP-Link, `.194` é um nginx. O `config.yaml` tem ainda um
  DVR Intelbras (`192.168.100.240`, canal 10, `cam-sala-tech`, desabilitado).
- **Como descobrir a câmera:** o **IP Utility** da Intelbras (broadcast de camada 2) lista `VIP-5440-IA` com o IP. Pelo terminal: `arp -a` + varredura
  da porta 554 (RTSP). Dica: varredura com centenas de sockets simultâneos dá **falso negativo**; teste por host ou em lotes pequenos.

## 3. Como o PC acessa a câmera (e a armadilha do DHCP)

### Solução que funcionou
Ligar o **cabo Ethernet do PC ao switch PoE** e fixar um IP na sub-rede da câmera **somente no adaptador Ethernet, sem gateway**
(PowerShell como administrador):

```powershell
netsh interface ipv4 set address name="Ethernet" source=static address=192.168.100.10 mask=255.255.255.0
```

O Wi-Fi continua em DHCP e com internet; a rota padrão fica no Wi-Fi. Verificado: Wi-Fi `192.168.18.7` (DHCP), conectividade "Internet"; Ethernet
`192.168.100.10` "LocalNetwork"; câmera responde em ~1 ms nas portas 80 e 554. Para devolver o Ethernet ao DHCP:

```powershell
netsh interface ipv4 set address name="Ethernet" source=dhcp
```

### O que NÃO fazer (derrubou a internet do PC duas vezes)
Adicionar um **segundo IP ao Wi-Fi** (`netsh interface ipv4 add address "Wi-Fi" ...` ou `New-NetIPAddress`, **mesmo com `-PolicyStore ActiveStore`**)
**desliga o DHCP do adaptador e descarta o IP DHCP** (`192.168.18.7`). Sintoma: o Chrome mostra `ERR_ADDRESS_UNREACHABLE`; `Get-NetConnectionProfile` mostra
`IPv4Connectivity = NoTraffic` (só o IPv6 segue com internet). Reverter (administrador):

```powershell
netsh interface ipv4 set address name="Wi-Fi" source=dhcp
netsh interface ipv4 set dnsservers name="Wi-Fi" source=dhcp
ipconfig /renew "Wi-Fi"
```

Depois de qualquer mudança de rede, confira: `(Get-NetIPInterface -InterfaceAlias Wi-Fi -AddressFamily IPv4).Dhcp` deve ser `Enabled` e a internet deve responder.

### Alternativas (não testadas até o fim)
- **Mudar o IP da câmera** para a LAN do PC (ex.: `192.168.18.70/24`, gateway `192.168.18.1`) pelo IP Utility ("Alterar IP"). Tentamos: o utilitário devolveu
  **"Senha incorreta"**: ele usa uma credencial própria (campo em "Config busca" ou numa caixa depois do OK), não a da câmera na API. A senha da câmera funciona em RTSP e HTTP.
  Antes de escolher o IP, confirme que está livre (`arp -a` + ping não bastam; um dispositivo pode não responder a ping mas ter entrada ARP).
- Pela API da câmera (CGI Dahua) é possível alterar a rede (`Network.eth0.IPAddress`); **não testado**.
- No **mini PC** o cenário muda (outra LAN): use a mesma ideia. Uma NIC (ou adaptador USB-Ethernet) com IP fixo `192.168.100.x/24` sem gateway, ou colocar a câmera na LAN do mini PC.

## 4. A câmera: modelo, acesso e configuração de encode

| Item | Valor |
|---|---|
| Modelo / firmware | Intelbras **VIP-5440-IA** (IPC, "Inicializado"), firmware `V3.120.00…` (como mostrado no IP Utility) |
| IP | `192.168.100.133` (estático). Portas abertas: **80** (web), **554** (RTSP), **37777** (protocolo Dahua) |
| Usuário | `admin`. Senha: **não versionada** (definida no cadastro da câmera) |
| Web | `http://192.168.100.133` (login pelo navegador; não use `/doc/page/login.asp`) |
| API de configuração | CGI estilo Dahua, autenticação **digest** |

### RTSP (URL)
```
rtsp://admin:<SENHA>@192.168.100.133:554/cam/realmonitor?channel=1&subtype=0    # stream principal
rtsp://admin:<SENHA>@192.168.100.133:554/cam/realmonitor?channel=1&subtype=1    # sub-stream
```
Senha com caractere especial precisa de percent-encoding na URL (`@`→`%40`, `:`→`%3A`, `/`→`%2F`). Um `OPTIONS`/`DESCRIBE` sem credencial responde `404`: é normal, não indica caminho errado.
O código **já força RTSP sobre TCP** (`app/rtsp/video_capture.py`, `OPENCV_FFMPEG_CAPTURE_OPTIONS=rtsp_transport;tcp`): perda de pacote UDP não é a causa de falhas.

### Encode: antes e depois (stream principal)

| Parâmetro | De fábrica (antes) | Atual (2026-12-11) |
|---|---|---|
| Compressão | H.265 | **H.264** |
| Resolução | 2688×1520 | **1280×720** (testado antes em 1920×1080) |
| FPS | 30 | **15** |
| Bitrate | 2048 kbps CBR | 2048 kbps CBR |
| GOP | 60 | 30 |
| Perfil | Main | Main |

Sub-stream (**não alterado**): H.265, 704×480, 30 fps, 512 kbps CBR, GOP 60. **Limite do hardware:** o sub-stream só aceita `D1, VGA, CIF`
(máx. 704×480), então ele não serve para detectar rosto distante. Capacidades do stream principal: resoluções `2688x1520, 2560x1440, 2048x1536, 2304x1296, 1080P, 1280x960, 720P`; compressão `H.264, H.265`.

### Ler e alterar a configuração pela API (CGI)
Use `curl -g` (**obrigatório**: sem `-g` o curl interpreta os colchetes `[0]` como globbing e o comando falha em silêncio, resposta vazia).
Guarde a senha numa variável de ambiente, não na linha de comando:

```powershell
$env:CAM_PASS = "<SENHA>"
# ler
curl.exe -g -s --digest -u "admin:$env:CAM_PASS" "http://192.168.100.133/cgi-bin/configManager.cgi?action=getConfig&name=Encode"
# capacidades
curl.exe -g -s --digest -u "admin:$env:CAM_PASS" "http://192.168.100.133/cgi-bin/encode.cgi?action=getConfigCaps&channel=0"
# alterar o stream principal (resposta esperada: OK; reler depois para confirmar)
$B = "Encode[0].MainFormat[0].Video"
curl.exe -g -s --digest -u "admin:$env:CAM_PASS" "http://192.168.100.133/cgi-bin/configManager.cgi?action=setConfig&$B.Compression=H.264&$B.resolution=1280x720&$B.Width=1280&$B.Height=720&$B.FPS=15&$B.GOP=30&$B.BitRateControl=CBR&$B.BitRate=2048&$B.Profile=Main"
Remove-Item Env:CAM_PASS
```

**Voltar ao padrão de fábrica:** `Compression=H.265`, `resolution=2688x1520` (`Width=2688`, `Height=1520`), `FPS=30`, `GOP=60`, `BitRate=2048`.
Depois de mudar o encode, o stream reinicia; **reinicie o servidor** (seção 5) para ele abrir o stream novo.

### Validar o stream fora do sistema
```powershell
ffprobe -v error -rtsp_transport tcp -show_entries stream=codec_name,width,height,avg_frame_rate -of default=nw=1 "rtsp://admin:<SENHA>@192.168.100.133:554/cam/realmonitor?channel=1&subtype=0"
ffmpeg -v error -rtsp_transport tcp -i "rtsp://admin:<SENHA>@192.168.100.133:554/cam/realmonitor?channel=1&subtype=0" -frames:v 60 -f null -
```
(O segundo decodifica 60 quadros sem salvar imagem. **Nunca** salve quadros em disco fora do projeto: dado biométrico.)

## 5. Subir o servidor do lab

```powershell
Copy-Item config.lab_local.yaml.example config.lab_local.yaml   # 1x; edite a senha (percent-encoding)
.\scripts\iniciar_lab.ps1                    # 1 pessoa (overlay do lab)
.\scripts\iniciar_lab.ps1 -Perfil sala       # sala multi-pessoa: config.tri.yaml,config.classroom.yaml,config.lab_local.yaml
.\scripts\iniciar_lab.ps1 -SemEspera         # pula a espera de 25 s
```

O script: confere o overlay e a porta RTSP 554 da câmera (**não use ping/`Test-Connection`**: deu falso negativo mesmo com a câmera ok), para o servidor
anterior na porta, espera 25 s, define as variáveis e roda `uvicorn`. Equivalente manual:

```powershell
$env:SIMULATION='0'; $env:REAL='1'; $env:RUNTIME_MODE='rtsp'
$env:ENABLE_DEBUG_SNAPSHOT='1'; $env:ENABLE_DEBUG_UI='1'
$env:PRESENCA_CONFIG_OVERLAY='config.lab_local.yaml'
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Painel: `http://127.0.0.1:8000/debug/vision`. Snapshot JSON: `GET /api/v1/live/debug-snapshot`. Vídeo: `GET /debug/mjpeg?camera_id=<id>&overlay=1&fps=10`.

**Medir:** `python scripts/lab_medir_60s.py` (60 s, só contagens: rosto observado, identificação, latências, desconexões, expressão, sonolência). Para o plano completo
(cenários por voz, estabilidade, carga) use `docs/testes/teste_guiado/` (ver `HANDOFF_MINI_PC.md`).

### O overlay `config.lab_local.yaml`
Substitui a lista `cameras:` do `config.yaml` por **só** a câmera Intelbras habilitada (o `config.yaml` tem webcam USB `cam-web`, DVR e a câmera, a maioria desabilitada).
Modelo versionado: `config.lab_local.yaml.example`. O arquivo real está no `.gitignore`. O `config.yaml` **não** foi alterado para o lab (o ajuste local de webcam `rtsp_url: "0"` do notebook é só local, não commite).

## 6. Estabilidade e resolução: o que medimos

### Problema original: travamento
Com o stream de fábrica (**H.265 2688×1520 30 fps**), o servidor em Python usava ~**480% de CPU** (8 threads) e o PC ficava em **100%**. O RTSP caía com `Failed to read RTSP frame`,
cada reconexão levava ~30 s (`Failed to read initial RTSP frame`), o painel mostrava "Câmera desconectada / Dados desatualizados", o dado chegou a **150 s de atraso**
e a detecção de pessoa a **922 ms**. Causa: decodificar HEVC de 5 MP só em CPU, mais YOLO de pessoa e celular e o encode do MJPEG do painel.

### Medições (notebook i5-11300H 4C/8T, GTX 1650 sem uso, 15,8 GB; 1 pessoa; 60 s)

| Configuração | Desconexões | Idade do dado | Análise | Detector de pessoa | Observação |
|---|---|---|---|---|---|
| H.265 2688×1520 30 fps | várias | até 150 s | 58 ms | até 922 ms | CPU 100%, RTSP caindo |
| H.264 1920×1080 15 fps (**modo simulado**) | 0 | 0,1 s | 34 ms | 124 ms | **medido com o detector falso** (rosto 1/56 sem sentido): os números de CPU subestimam o custo real |
| H.264 1280×720 15 fps (**modo real**) | 0 | 0,12 s | 58 ms | 172 ms | rosto **60/60**, identificado **60/60**, conf. 0,87; CPU total ainda ~100% |

**Atenção:** a decisão por 720p foi tomada *antes* de descobrir o modo simulado (seção 1, item 1). **1080p em modo real não foi medido.** Faça essa medição
(`scripts/lab_medir_60s.py` em cada resolução) antes de fixar a resolução do mini PC.

### Custo do detector de rosto (YuNet, CPU, uma chamada, notebook)
`1920×1080`: **164 ms** · `1280×720`: **66 ms** · `960×540`: **38 ms**. O YuNet roda no quadro inteiro; a face_pipeline usa `skip_if_busy` (pula quadros se estiver ocupada).

### Tamanho do rosto
Com a pessoa de pé no enquadramento, o YuNet isolado (limiar 0,05) achou o rosto com **score 0,93**, ~75×106 px num quadro de 1280×720. Rostos do fundo da sala ficam em
~20×28 px (score 0,88 a 0,9) e são descartados por `vision.presence.min_face_size: 40`. Para sala cheia com alunos distantes é preciso mais resolução (1080p ou mais) e,
provavelmente, mais CPU: **meça no mini PC**.

### Parâmetros do pipeline relevantes (config.yaml)
`yunet_score_threshold: 0.55` · `min_face_area_ratio: 0.0005` · `face_aspect 0.45–1.55` · `vision.presence.min_face_size: 40` · `th_on 0.75 / th_off 0.68` ·
`match_margin 0.10` · `single_subject_mode: true` (1 pessoa; o overlay `config.classroom.yaml` desliga para N pessoas) · `presence.always_on: true` (ignora a janela 07:00–07:20 e 13:00–13:20).

## 7. Correção de código feita hoje
`app/main.py`, `/debug/mjpeg`: o viewer `/debug/vision` pede `camera_id=cam-web` (fixo em `app/static/debug_vision.html`, `ClassroomLiveView.tsx`, `LiveClassView.tsx`). Quando essa
câmera não existe (aqui o id é `cam-vip-5440-01`), o endpoint mostrava o placeholder **"Aguardando camera ou modelos..."** para sempre. Agora, se o `camera_id` pedido não está em
`orchestrator.readers`, usa a primeira câmera ativa. Teste: `pytest tests/test_m2_proxy_paths.py`. Os `cam-web` fixos nas telas **continuam lá** (a correção é no servidor).

## 8. Reconhecimento facial e bancos de dados

- **Embedding:** `facenet-pytorch` `InceptionResnetV1(pretrained='vggface2')`, 512 dimensões, `model_version = facenet-pytorch-vggface2-512d-v1`. Os pesos
  (`20180402-114759-vggface2.pt`, 111 898 327 bytes, SHA-256 `281cebca8662831a…`) são baixados pelo `facenet-pytorch` **na primeira execução** para
  `~/.cache/torch/checkpoints/` (precisa de internet). Mini PC offline: copie esse arquivo do notebook para a mesma pasta. Embeddings de outro modelo **não** são compatíveis: cadastre de novo.
- **Banco local:** `data/dulino_edge.db` (SQLite) **não está no git** e guarda cadastro e biometria. O clone começa **sem ninguém cadastrado**; faça o cadastro facial no mini PC.
- **Duas cópias, dois bancos:** a pasta `Presenca/` (branch `feat/m2-enrollment-production`) e `_facial_enroll_prod/` (worktree, `main`) têm **bancos diferentes** (alunos diferentes). Subir
  o servidor da cópia errada mostra identidades "fantasmas" de outro cadastro: não é bug de exclusão. Produção = `main` (`AGENTS.md`).
- Cadastro de teste usado no lab: um aluno de teste ("TEste") existe só no banco do notebook; foi reconhecido com confiança média 0,87.

## 9. Diagnóstico rápido

| Sintoma | Causa provável | Ação |
|---|---|---|
| Pessoa detectada, **rosto nunca observado**, `face_size 0`, `no_face_candidate`, ninguém reconhecido | Servidor em modo **simulado** | Log tem `using_simulation_detector`? Subir com `SIMULATION=0 REAL=1` (seção 1) |
| `/debug/vision` sem imagem, "Aguardando camera ou modelos..." | câmera `cam-web` inexistente (corrigido) ou snapshot desligado | Código atual + `ENABLE_DEBUG_SNAPSHOT=1` |
| `/debug/mjpeg` 404 `Debug snapshot disabled` | falta `ENABLE_DEBUG_SNAPSHOT=1` | Definir a variável |
| Chrome `ERR_ADDRESS_UNREACHABLE`, internet só IPv6 | DHCP do Wi-Fi desligado por 2º IP | Restaurar DHCP (seção 3) |
| Câmera não responde a ping, mas ARP tem o MAC | PC fora da sub-rede `192.168.100.x` | IP fixo no Ethernet (seção 3) |
| RTSP "Failed to read initial RTSP frame" logo após reiniciar | sessões penduradas por `Stop-Process -Force` | Esperar ~25 s; `iniciar_lab.ps1` já espera |
| RTSP cai, dado velho, CPU 100% | decodificação pesada (H.265 5 MP) | Baixar resolução/FPS/codec no encode (seção 4) |
| `curl` ao CGI volta vazio e nada muda | colchetes interpretados como globbing | Usar `curl -g` |
| `Test-Connection`/ping falha, porta 554 abre | falso negativo | Testar a porta 554 |
| IP Utility "Senha incorreta" ao alterar IP | utilitário usa credencial própria | Campo de senha em "Config busca"; ou use IP fixo no Ethernet |
| Identidade de uma pessoa "que foi excluída" | banco da outra cópia | Seção 8 |

## 10. O que NÃO foi validado (não assuma)

- **1080p ou maior em modo real** (seção 6); mini PC (Ryzen 5 5500U) ainda não medido: o notebook tem CPU mais forte.
- **Multi-pessoa e multi-câmera** (rampa 1 → 3 → 5 → 10): só 1 a 2 pessoas apareceram, uma delas sem cadastro.
- Reconhecimento com várias pessoas cadastradas; confusão entre cadastros parecidos.
- Mudar o IP da câmera pela API/IP Utility (seção 3).
- Estabilidade por horas (a sessão de medição mais longa foi de 60 s).

## 11. Segurança

- Senha da câmera, `.env`, tokens: nunca no git, em logs ou em chat. `config.lab_local.yaml` está no `.gitignore`.
- O JWT `anon` do Supabase em `scripts/_gen_smoke_secrets.py` segue pendente (ver `HANDOFF_MINI_PC.md`, seção 9).
- Imagens e embeddings não saem do projeto (LGPD): `scripts/lab_medir_60s.py` e o runner de teste imprimem só contagens.
- Mudanças na câmera (encode) e na rede do PC afetam outros usuários da rede: registre o valor original antes (seção 4).
