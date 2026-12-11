# Inicia o servidor do lab (camera Intelbras VIP-5440-IA) em modo REAL.
# Nao contem senha: a URL RTSP com a senha fica em config.lab_local.yaml (local, no .gitignore).
# Documentacao completa: docs/testes/teste_guiado/LAB_CAMERA_INTELBRAS.md
#
# Uso (PowerShell, de qualquer pasta):
#   .\scripts\iniciar_lab.ps1                      # 1 pessoa, overlay do lab
#   .\scripts\iniciar_lab.ps1 -Perfil sala         # sala multi-pessoa (tri + classroom + lab)
#   .\scripts\iniciar_lab.ps1 -SemEspera           # nao espera as sessoes RTSP expirarem
#   .\scripts\iniciar_lab.ps1 -Porta 8001 -CameraIp 192.168.100.133
param(
    [ValidateSet('solo', 'sala')]
    [string]$Perfil = 'solo',
    [switch]$SemEspera,
    [int]$Porta = 8000,
    [string]$CameraIp = '192.168.100.133'
)

$ErrorActionPreference = 'Stop'
# raiz do repositorio = pasta acima de scripts/
Set-Location (Split-Path -Parent $PSScriptRoot)

# 1. Pre-requisitos
if (-not (Test-Path '.\config.lab_local.yaml')) {
    Write-Host 'Falta config.lab_local.yaml. Copie config.lab_local.yaml.example e preencha a senha da camera.' -ForegroundColor Red
    exit 1
}
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host 'python nao encontrado no PATH.' -ForegroundColor Red
    exit 1
}
# Testa a porta RTSP (554), que e o que o sistema usa (ping/Test-Connection da falso negativo aqui)
$tcp = New-Object System.Net.Sockets.TcpClient
$rtspOk = $false
try {
    $ar = $tcp.BeginConnect($CameraIp, 554, $null, $null)
    $rtspOk = $ar.AsyncWaitHandle.WaitOne(3000) -and $tcp.Connected
} catch { $rtspOk = $false } finally { $tcp.Close() }
if (-not $rtspOk) {
    Write-Host "Camera $CameraIp nao responde na porta RTSP 554." -ForegroundColor Red
    Write-Host 'Confira: cabo no switch PoE e IP fixo 192.168.100.10/24 (sem gateway) no adaptador Ethernet.'
    Write-Host 'Nao adicione um 2o IP ao Wi-Fi: isso desliga o DHCP e derruba a internet (ver doc).'
    exit 1
}

# 2. Para o servidor anterior na mesma porta (se houver)
$conn = Get-NetTCPConnection -LocalPort $Porta -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
if ($conn) {
    Write-Host "Parando servidor anterior (pid $($conn.OwningProcess))..."
    Stop-Process -Id $conn.OwningProcess -Force
    if (-not $SemEspera) {
        # Encerrar a forca deixa sessoes RTSP penduradas na camera; subir logo falha por minutos.
        Write-Host 'Aguardando 25 s para a camera liberar as sessoes RTSP...'
        Start-Sleep -Seconds 25
    }
}

# 3. Ambiente: modo REAL. SEM isso o padrao e SIMULATION=1 = detector falso (nunca acha rosto,
#    nunca reconhece ninguem). O clone nao traz .env, entao estas variaveis sao obrigatorias.
$env:SIMULATION = '0'
$env:REAL = '1'
$env:RUNTIME_MODE = 'rtsp'
$env:ENABLE_DEBUG_SNAPSHOT = '1'   # sem isso /debug/mjpeg responde 404 e o painel fica sem imagem
$env:ENABLE_DEBUG_UI = '1'
if ($Perfil -eq 'sala') {
    $env:PRESENCA_CONFIG_OVERLAY = 'config.tri.yaml,config.classroom.yaml,config.lab_local.yaml'
} else {
    $env:PRESENCA_CONFIG_OVERLAY = 'config.lab_local.yaml'
}

Write-Host ''
Write-Host "Perfil: $Perfil | overlay: $($env:PRESENCA_CONFIG_OVERLAY)"
Write-Host "Painel de debug: http://127.0.0.1:$Porta/debug/vision" -ForegroundColor Green
Write-Host 'Confira no log: using_realtime_detector (yunet) e embedder facenet. Ctrl+C para parar.'
Write-Host ''
python -m uvicorn app.main:app --host 127.0.0.1 --port $Porta
