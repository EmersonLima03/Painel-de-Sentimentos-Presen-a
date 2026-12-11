# Boot Edge — perfil piloto controlado (TRI overlay + LXP Simulator).
# Nao altera config.tri.yaml / app/vision. Nao conecta LXP producao.
# Secrets: apenas .env local (nao commitado).

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$envFile = Join-Path $Root ".env"
if (Test-Path $envFile) {
  Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*#' -or $_ -match '^\s*$') { return }
    $pair = $_.Split('=', 2)
    if ($pair.Length -eq 2) {
      $k = $pair[0].Trim()
      $v = $pair[1].Trim().Trim('"')
      if ($k -and -not [string]::IsNullOrEmpty([Environment]::GetEnvironmentVariable($k))) { return }
      [Environment]::SetEnvironmentVariable($k, $v, "Process")
    }
  }
}

# Contrato piloto (sobrescreve defaults de lab)
$env:PRESENCA_CONFIG_OVERLAY = "config.tri.yaml"
$env:MODULE_LXP_MODE = "simulator"
$env:LXP_SIM_ATTENDANCE_URL = "https://zasbmqwwkecmjbebejev.supabase.co/functions/v1/attendance-events"
$env:CLOUD_ORGANIZATION_ID = "11111111-1111-1111-1111-111111111111"
$env:CLOUD_SCHOOL_ID = "44444444-4444-4444-4444-444444444444"

if (-not $env:LXP_SIM_INTEGRATION_TOKEN) {
  # Token de homologacao do Simulator (mesmo plaintext dos scripts fase5b). Nao e LXP producao.
  $env:LXP_SIM_INTEGRATION_TOKEN = "homolog-lxp-sim-token-v1"
}

Write-Host "PRESENCA_CONFIG_OVERLAY=$env:PRESENCA_CONFIG_OVERLAY"
Write-Host "MODULE_LXP_MODE=$env:MODULE_LXP_MODE"
Write-Host "CLOUD_SCHOOL_ID=$env:CLOUD_SCHOOL_ID"
Write-Host "LXP_SIM_ATTENDANCE_URL=$env:LXP_SIM_ATTENDANCE_URL"
Write-Host "LXP_SIM_INTEGRATION_TOKEN set=$([bool]$env:LXP_SIM_INTEGRATION_TOKEN)"
Write-Host "LXP_SIM_ANON_KEY set=$([bool]$env:LXP_SIM_ANON_KEY)"

if (-not (Test-Path ".\venv\Scripts\python.exe")) {
  throw "venv nao encontrado. Crie/ative o venv antes."
}

# Mata Edge anterior na porta 8000 (somente localhost), se houver
$listeners = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
foreach ($l in $listeners) {
  try {
    Stop-Process -Id $l.OwningProcess -Force -ErrorAction SilentlyContinue
    Write-Host "Stopped PID $($l.OwningProcess) on :8000"
  } catch {}
}
Start-Sleep -Seconds 2

& .\venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
