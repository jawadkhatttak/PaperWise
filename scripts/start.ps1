<#
Starts the database and PaperWise on http://127.0.0.1:8000 (Ctrl+C to stop).
Usage:  .\scripts\start.ps1  [-NoBrowser]
#>
param([switch]$NoBrowser)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$python = Join-Path $backend '.venv\Scripts\python.exe'

if (-not (Test-Path $python)) { throw 'Run .\scripts\setup.ps1 first.' }
& (Join-Path $PSScriptRoot 'db.ps1') start
if (-not (Test-Path (Join-Path $root 'frontend\dist\index.html'))) {
    throw 'The web interface is not built. Run: cd frontend; npm run build'
}

$port = 8000
$envFile = Join-Path $root '.env'
if (Test-Path $envFile) {
    $line = Get-Content $envFile | Where-Object { $_ -match '^\s*API_PORT\s*=\s*(\d+)' } | Select-Object -Last 1
    if ($line -match '(\d+)') { $port = [int]$Matches[1] }
}
if (-not $NoBrowser) {
    # Open the browser once the server answers.
    Start-Job -ScriptBlock {
        param($url)
        for ($i = 0; $i -lt 60; $i++) {
            try { Invoke-WebRequest "$url/api/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; Start-Process $url; break }
            catch { Start-Sleep -Seconds 1 }
        }
    } -ArgumentList "http://127.0.0.1:$port" | Out-Null
}

Write-Host "PaperWise: http://127.0.0.1:$port" -ForegroundColor Green
Push-Location $backend
try { & $python -m app.cli serve } finally { Pop-Location }
