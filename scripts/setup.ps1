<#
  Novda AI — o'rnatish skripti (Windows PowerShell 5.1+).

  Ishlatish (loyiha ildizidan):
      powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
      powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -BuildData   # bazani ham qayta quradi

  Nima qiladi:
    1) Python 3.11+, Node.js 18+, npm borligini tekshiradi
    2) .venv yaratadi va server kutubxonalarini o'rnatadi
    3) Expo ilovasi kutubxonalarini o'rnatadi (app\node_modules)
    4) .env yo'q bo'lsa, .env.example'dan nusxa oladi
    5) -BuildData berilsa: Excel, siat.stat.uz, lex.uz, OSM ma'lumotlaridan DuckDB bazasini quradi
#>
param(
    [switch]$BuildData,
    [switch]$SkipApp
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Write-Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "    [OK] $msg" -ForegroundColor Green }
function Write-Bad($msg)  { Write-Host "    [XATO] $msg" -ForegroundColor Red }

# ---------- 1. Muhitni tekshirish ----------
Write-Step "Muhitni tekshirish"
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Bad "Python topilmadi. O'rnating:  winget install -e --id Python.Python.3.12"
    exit 1
}
$pyVer = (& python -c "import sys; print('%d.%d' % sys.version_info[:2])").Trim()
$parts = $pyVer.Split('.')
if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 11)) {
    Write-Bad "Python $pyVer eski. 3.11+ kerak:  winget install -e --id Python.Python.3.12"
    exit 1
}
Write-Ok "Python $pyVer"

$node = Get-Command node -ErrorAction SilentlyContinue
if (-not $node -and -not $SkipApp) {
    Write-Bad "Node.js topilmadi. O'rnating:  winget install -e --id OpenJS.NodeJS.LTS"
    exit 1
}
if ($node) { Write-Ok ("Node.js " + (& node --version)) }
$npm = Get-Command npm -ErrorAction SilentlyContinue
if ($npm) { Write-Ok ("npm " + (& npm.cmd --version)) }

# ---------- 2. Python virtual muhit ----------
Write-Step "Python virtual muhit (.venv)"
$venvPy = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { Write-Bad "venv yaratilmadi"; exit 1 }
}
& $venvPy -m pip install --upgrade pip -q
& $venvPy -m pip install -r backend\requirements.txt -q
if ($LASTEXITCODE -ne 0) { Write-Bad "pip install muvaffaqiyatsiz"; exit 1 }
& $venvPy -c "import fastapi, duckdb, pandas, rapidfuzz, anthropic, selectolax, fpdf; print('    [OK] server kutubxonalari import qilindi')"
if ($LASTEXITCODE -ne 0) { Write-Bad "kutubxonalar import qilinmadi"; exit 1 }

# ---------- 3. Expo ilova ----------
if (-not $SkipApp) {
    Write-Step "Expo ilova kutubxonalari (app)"
    Push-Location (Join-Path $Root "app")
    & npm.cmd install --no-audit --no-fund
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Write-Bad "npm install muvaffaqiyatsiz"; exit 1 }
    Write-Ok "app\node_modules tayyor"
}

# ---------- 4. .env ----------
Write-Step ".env fayli"
if (-not (Test-Path (Join-Path $Root ".env"))) {
    Copy-Item (Join-Path $Root ".env.example") (Join-Path $Root ".env")
    Write-Ok ".env yaratildi (.env.example'dan). Kalitlarni o'zingiz qo'shing."
} else {
    Write-Ok ".env allaqachon bor (o'zgartirilmadi)"
}

# ---------- 5. Ma'lumotlar bazasi ----------
$db = Join-Path $Root "backend\data\novda.duckdb"
if ($BuildData -or -not (Test-Path $db)) {
    Write-Step "Ma'lumotlar bazasini qurish (bir necha daqiqa)"
    Push-Location (Join-Path $Root "backend")
    & $venvPy -m etl.build_all
    $code = $LASTEXITCODE
    Pop-Location
    if ($code -ne 0) { Write-Bad "Baza qurilmadi"; exit 1 }
} else {
    Write-Ok "Baza bor: backend\data\novda.duckdb (qayta qurish uchun -BuildData)"
}

Write-Host "`nTayyor. Ishga tushirish:  powershell -ExecutionPolicy Bypass -File scripts\start.ps1" -ForegroundColor Green
exit 0
