<#
  Novda AI - bitta buyruq bilan ishga tushirish (Windows PowerShell 5.1+).

  Ishlatish (loyiha ildizidan):
      powershell -ExecutionPolicy Bypass -File scripts\start.ps1
      powershell -ExecutionPolicy Bypass -File scripts\start.ps1 -Offline   # internetsiz (sahna rejimi)

  Nima qiladi:
    1) Server (FastAPI, port 8000) ni fon rejimida ishga tushiradi va tayyor bo'lishini kutadi
    2) Web manzil va telefon uchun manzilni chiqaradi
    3) Expo'ni ishga tushiradi: terminalda Expo Go uchun QR kod chiqadi, web http://localhost:8081 da ochiladi
    Ctrl+C bosilganda server ham to'xtatiladi.
#>
param(
    [switch]$Offline,
    [int]$Port = 8000,
    [int]$WebPort = 8081
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    [OK] $msg" -ForegroundColor Green }
function Write-Bad($msg)  { Write-Host "    [XATO] $msg" -ForegroundColor Red }

$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { Write-Bad "Avval o'rnating:  powershell -ExecutionPolicy Bypass -File scripts\setup.ps1"; exit 1 }
if (-not (Test-Path (Join-Path $Root "app\node_modules"))) { Write-Bad "app\node_modules yo'q. setup.ps1 ni ishga tushiring."; exit 1 }

$db = Join-Path $Root "backend\data\novda.duckdb"
if (-not (Test-Path $db)) {
    Write-Step "Baza topilmadi - quriladi (bir necha daqiqa)"
    if ($Offline) { $env:DATA_MODE = 'offline' }
    Push-Location (Join-Path $Root "backend")
    & $venvPy -X utf8 -m etl.build_all
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Write-Bad "Baza qurilmadi"; exit 1 }
}

$logDir = Join-Path $Root "backend\data\logs"
New-Item -ItemType Directory -Force $logDir | Out-Null

function Test-Health {
    try { $r = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health" -TimeoutSec 3; return $r.ok } catch { return $false }
}

# ---------- 1. Server ----------
Write-Step "Server (port $Port)"
$server = $null
if (Test-Health) {
    Write-Ok "Server allaqachon ishlayapti - o'sha ishlatiladi"
} else {
    if ($Offline) { $env:DATA_MODE = 'offline' } else { Remove-Item Env:DATA_MODE -ErrorAction SilentlyContinue }
    $server = Start-Process -FilePath $venvPy -PassThru -WindowStyle Hidden `
        -WorkingDirectory (Join-Path $Root "backend") `
        -ArgumentList "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "$Port" `
        -RedirectStandardOutput (Join-Path $logDir "server.out") -RedirectStandardError (Join-Path $logDir "server.err")
    $ok = $false
    for ($i = 0; $i -lt 90; $i++) {
        Start-Sleep -Milliseconds 700
        if (Test-Health) { $ok = $true; break }
        if ($server.HasExited) { break }
    }
    if (-not $ok) {
        Write-Bad "Server ishga tushmadi. Log: backend\data\logs\server.err"
        Get-Content (Join-Path $logDir "server.err") -Tail 15
        if ($server -and -not $server.HasExited) { & taskkill.exe /PID $server.Id /T /F | Out-Null }
        exit 1
    }
    Write-Ok "Server tayyor: http://localhost:$Port/api/health"
}
$h = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/api/health"
$llm = if ($h.llm_active) { "Claude ulangan ($($h.model))" } else { "Claude kaliti yo'q - oddiy (shablon) rejim" }
$voice = if ($h.voice.available) { "VoiceLab ulangan" } else { "ovoz o'chiq: $($h.voice.reason)" }
$auth = if ($h.auth -eq 'oneid') { "OneID: haqiqiy kalitlar bilan" } else { "OneID: DEMO rejim (to'qima foydalanuvchi; kalitlar .env'da yo'q)" }
Write-Ok "$llm; $voice; rejim: $($h.data_mode)"
Write-Ok $auth
$maps = if ($h.maps.engine -eq 'yandex') { "Xarita: Yandex 3D + ko'cha panoramasi" } elseif ($h.maps.reason -eq 'offline') { "Xarita: oddiy (oflayn rejim)" } else { "Xarita: oddiy (Yandex kaliti .env'da yo'q)" }
Write-Ok $maps

# ---------- 2. Manzillar ----------
$lan = $null
try {
    $lan = (Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } |
            Select-Object -First 1).IPv4Address.IPAddress
} catch { }

Write-Host ""
Write-Host "  ==================================================" -ForegroundColor Green
Write-Host "   Novda AI ishga tushdi" -ForegroundColor Green
Write-Host "   Web:      http://localhost:$WebPort" -ForegroundColor Green
if ($lan) {
Write-Host "   Tarmoqda: http://${lan}:$WebPort  (shu Wi-Fi'dagi boshqa qurilmalar)" -ForegroundColor Green
}
Write-Host "   API:      http://localhost:$Port/docs" -ForegroundColor Green
Write-Host "   Telefon:  Expo Go ilovasida pastdagi QR kodni skanerlang" -ForegroundColor Green
Write-Host "             (telefon va kompyuter bitta Wi-Fi'da bo'lsin; Windows Firewall" -ForegroundColor Green
Write-Host "              python.exe uchun so'rasa - 'Allow' bosing, port $Port)" -ForegroundColor Green
Write-Host "   To'xtatish: Ctrl+C" -ForegroundColor Green
Write-Host "  ==================================================" -ForegroundColor Green
Write-Host ""

# ---------- 3. Expo (QR kod shu yerda chiqadi) ----------
Push-Location (Join-Path $Root "app")
try {
    & npx.cmd expo start --lan --port $WebPort
} finally {
    Pop-Location
    if ($server -and -not $server.HasExited) {
        & taskkill.exe /PID $server.Id /T /F | Out-Null   # .venv python ishga tushirgichi + uvicorn jarayoni
        Write-Host "Server to'xtatildi." -ForegroundColor Yellow
    }
}
