<#
Run this after pulling or changing the code. It backs up first, then brings the database schema
up to date. start.ps1 does not run migrations, so without this the app answers 503 "not set up"
after an update that adds a column.

Usage:  .\scripts\update.ps1 [-SkipBackup]
#>
param([switch]$SkipBackup)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root 'backend\.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run .\scripts\setup.ps1 first.' }

& (Join-Path $PSScriptRoot 'db.ps1') start
if (-not $SkipBackup) { & (Join-Path $PSScriptRoot 'backup.ps1') }

Push-Location (Join-Path $root 'backend')
try {
    & $python -m app.cli setup
    if ($LASTEXITCODE -ne 0) { throw 'The database update failed. Your backup is unchanged; see the message above.' }
} finally { Pop-Location }
Write-Host 'Updated. If PaperWise is running, restart it so it reads the new schema and indexes.' -ForegroundColor Green
