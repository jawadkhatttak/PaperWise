<#
Backs up everything Git does not hold: the database, the curated and raw content, and optionally
the OCR cache and your .env. The backup is written OUTSIDE the project folder because it contains
third-party textbook text and, with -IncludeEnv, your API keys. Never commit or share it.

Usage:  .\scripts\backup.ps1 [-Destination D:\Backups] [-IncludeOcr] [-IncludeEnv]
Default destination: a PaperWise_backups folder next to the project folder.
It only reads the database and the project files; it changes nothing in them.
#>
param(
    [string]$Destination,
    [switch]$IncludeOcr,
    [switch]$IncludeEnv
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$bin = Join-Path $root '.pg\pgsql\bin'
$port = 5433

if (-not $Destination) { $Destination = Join-Path (Split-Path -Parent $root) 'PaperWise_backups' }
New-Item -ItemType Directory -Force $Destination | Out-Null
$Destination = (Resolve-Path $Destination).Path
if ($Destination.TrimEnd('\').StartsWith($root.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw "The destination must be outside the project folder ($root). A backup inside it could be committed."
}

& (Join-Path $PSScriptRoot 'db.ps1') start
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$folder = Join-Path $Destination "paperwise-$stamp"
New-Item -ItemType Directory -Force $folder | Out-Null

# 1. Database (custom format; restore with pg_restore).
$dump = Join-Path $folder 'paperwise.dump'
& (Join-Path $bin 'pg_dump.exe') -h 127.0.0.1 -p $port -U paperwise -Fc -f $dump paperwise
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed.' }
& (Join-Path $bin 'pg_restore.exe') --list $dump | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'The database dump cannot be read back; the backup is not usable.' }

# 2. Files that Git does not protect.
$paths = @('data\curated', 'data\raw')
if ($IncludeOcr) { $paths += 'data\processed\ocr' }
if ($IncludeEnv) { $paths += '.env' }
$items = $paths | ForEach-Object { Join-Path $root $_ } | Where-Object { Test-Path $_ }
Compress-Archive -Path $items -DestinationPath (Join-Path $folder 'files.zip') -CompressionLevel Optimal

Write-Host "Backup written to $folder" -ForegroundColor Green
Write-Host 'Keep it private. To check a restore, use the TEST database only:'
Write-Host "  $bin\pg_restore.exe --clean --if-exists -h 127.0.0.1 -p $port -U paperwise -d paperwise_test `"$dump`""
Write-Host 'Browser progress is not in this backup: export it from the Progress page.'
