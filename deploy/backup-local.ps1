# Local daily backup for Eidolon-SC: the database (WAL-safe) and .env, zipped to G:.
# Keeps the newest 14 archives. No cloud, no keys.

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$database = Join-Path $root "backend\data\eidolon.db"
$envFile = Join-Path $root ".env"
$python = Join-Path $root "backend\.venv\Scripts\python.exe"
$destination = "G:\EidolonBackup"
$keep = 14

if (-not (Test-Path $database)) { Write-Host "skip: no database yet"; exit 0 }
if (-not (Test-Path $python)) { Write-Host "skip: no venv python"; exit 1 }

New-Item -ItemType Directory -Force -Path $destination | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmm"
$work = Join-Path $env:TEMP ("eidolon-backup-" + $stamp)
New-Item -ItemType Directory -Force -Path $work | Out-Null

$copy = Join-Path $work "eidolon.db"
& $python -c "import sqlite3,sys; s=sqlite3.connect(sys.argv[1]); d=sqlite3.connect(sys.argv[2]); s.backup(d); d.close(); s.close()" $database $copy
if (-not (Test-Path $copy)) { Write-Host "failed: sqlite backup produced nothing"; exit 1 }

if (Test-Path $envFile) { Copy-Item $envFile (Join-Path $work ".env") -Force }

$archive = Join-Path $destination ("eidolon-" + $stamp + ".zip")
Compress-Archive -Path (Join-Path $work "*") -DestinationPath $archive -Force
Remove-Item $work -Recurse -Force

Get-ChildItem $destination -Filter "eidolon-*.zip" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $keep |
    ForEach-Object { Remove-Item $_.FullName -Force }

$size = [math]::Round((Get-Item $archive).Length / 1MB, 1)
Write-Host ("backup ok: " + $archive + " (" + $size + " MB)")
