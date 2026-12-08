<#
Manages the portable PostgreSQL in .pg\ (no administrator rights, listens on 127.0.0.1 only).
Usage:  .\scripts\db.ps1 setup | start | stop | status
#>
param([Parameter(Mandatory = $true)][ValidateSet('setup', 'start', 'stop', 'status')][string]$Action)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$pg = Join-Path $root '.pg'
$bin = Join-Path $pg 'pgsql\bin'
$data = Join-Path $pg 'data'
$log = Join-Path $pg 'postgres.log'
$port = 5433
$version = '18.6-1'

function Get-Binaries {
    if (Test-Path (Join-Path $bin 'pg_ctl.exe')) { return }
    New-Item -ItemType Directory -Force $pg | Out-Null
    $zip = Join-Path $pg 'pg.zip'
    Write-Host "Downloading PostgreSQL $version binaries (about 340 MB)..."
    & curl.exe -sS -L "https://get.enterprisedb.com/postgresql/postgresql-$version-windows-x64-binaries.zip" -o $zip
    if ($LASTEXITCODE -ne 0) { throw 'Download failed.' }
    # Only bin, lib and share are needed; skipping pgAdmin and symbols saves about 800 MB.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($zip)
    try {
        foreach ($entry in $archive.Entries) {
            if ($entry.FullName -notmatch '^pgsql/(bin|lib|share)/' -or $entry.FullName.EndsWith('/')) { continue }
            $target = Join-Path $pg $entry.FullName
            New-Item -ItemType Directory -Force (Split-Path -Parent $target) | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $true)
        }
    } finally { $archive.Dispose() }
    Remove-Item $zip
}

function Test-Running {
    if (-not (Test-Path (Join-Path $data 'PG_VERSION'))) { return $false }
    & (Join-Path $bin 'pg_ctl.exe') -D $data status | Out-Null
    return ($LASTEXITCODE -eq 0)
}

function Start-Database {
    if (Test-Running) { Write-Host "PostgreSQL already running on port $port."; return }
    # Start-Process detaches the server so it does not hold this console's output handles open.
    $arguments = "-D `"$data`" -l `"$log`" -o `"-p $port -h 127.0.0.1`" -w start"
    $process = Start-Process -FilePath (Join-Path $bin 'pg_ctl.exe') -ArgumentList $arguments -WindowStyle Hidden -PassThru
    $process.WaitForExit()
    if (-not (Test-Running)) { throw "PostgreSQL did not start. See $log" }
    Write-Host "PostgreSQL started on 127.0.0.1:$port."
}

switch ($Action) {
    'setup' {
        Get-Binaries
        if (-not (Test-Path (Join-Path $data 'PG_VERSION'))) {
            # Local trust authentication: single-user machine, loopback only.
            & (Join-Path $bin 'initdb.exe') -D $data -U paperwise -A trust -E UTF8 --locale=C
            if ($LASTEXITCODE -ne 0) { throw 'initdb failed.' }
        }
        Start-Database
        foreach ($name in 'paperwise', 'paperwise_test') {
            $exists = & (Join-Path $bin 'psql.exe') -h 127.0.0.1 -p $port -U paperwise -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$name'"
            if ($exists -ne '1') {
                & (Join-Path $bin 'createdb.exe') -h 127.0.0.1 -p $port -U paperwise $name
                Write-Host "Created database $name."
            }
        }
    }
    'start' { Start-Database }
    'stop' {
        if (Test-Running) { & (Join-Path $bin 'pg_ctl.exe') -D $data -m fast -w stop } else { Write-Host 'PostgreSQL is not running.' }
    }
    'status' { if (Test-Running) { Write-Host "Running on port $port." } else { Write-Host 'Stopped.' } }
}
