<#
First-time setup: database, Python and Node packages, web build, then data import.
Safe to run again. Usage:  .\scripts\setup.ps1  [-SkipIngest]
#>
param([switch]$SkipIngest)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

function Invoke-Checked {
    param([string]$Description, [scriptblock]$Command)
    Write-Host "`n== $Description" -ForegroundColor Cyan
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Description failed." }
}

if (-not (Test-Path (Join-Path $root '.env'))) {
    Copy-Item (Join-Path $root '.env.example') (Join-Path $root '.env')
    Write-Host 'Created .env. Add a free AI provider key to it for written answers.'
}

Write-Host "`n== Database" -ForegroundColor Cyan
& (Join-Path $PSScriptRoot 'db.ps1') setup

if (-not (Test-Path $python)) {
    Invoke-Checked 'Creating the Python environment' { py -3.12 -m venv (Join-Path $backend '.venv') }
}
Invoke-Checked 'Installing Python packages' { & $python -m pip install -q -r (Join-Path $backend 'requirements.txt') }

Push-Location $frontend
try {
    Invoke-Checked 'Installing web packages' { npm install --no-audit --no-fund }
    Invoke-Checked 'Building the web interface' { npm run build }
} finally { Pop-Location }

Push-Location $backend
try {
    if ($SkipIngest) {
        Invoke-Checked 'Creating database tables' { & $python -m app.cli setup }
    } else {
        # Scanned textbooks are OCRed once (about 80 minutes for four); results are cached.
        Invoke-Checked 'Importing textbooks and papers' { & $python -m app.cli ingest }
    }
} finally { Pop-Location }

Write-Host "`nSetup finished. Start PaperWise with: .\scripts\start.ps1" -ForegroundColor Green
