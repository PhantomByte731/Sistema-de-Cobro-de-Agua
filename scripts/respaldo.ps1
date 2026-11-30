# Respaldo diario de la base de datos agua_db (ver docs/instalacion-windows.md, paso 9).
# Guarda agua_db_AAAA-MM-DD_HHMM.sql en la carpeta indicada y borra los de mas de 30 dias.
#
#   powershell -ExecutionPolicy Bypass -File C:\CobroAgua\scripts\respaldo.ps1

param(
    [string]$Destino = 'C:\CobroAgua\respaldos',
    [string]$Credenciales = 'C:\CobroAgua\respaldo.cnf',
    [string]$MySqlBin = 'C:\Program Files\MySQL\MySQL Server 8.4\bin',
    [int]$Dias = 30
)

$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force $Destino | Out-Null
$archivo = Join-Path $Destino ('agua_db_{0:yyyy-MM-dd_HHmm}.sql' -f (Get-Date))

& (Join-Path $MySqlBin 'mysqldump.exe') "--defaults-extra-file=$Credenciales" --single-transaction `
    --no-tablespaces --default-character-set=utf8mb4 "--result-file=$archivo" agua_db
if ($LASTEXITCODE -ne 0) { throw "mysqldump fallo con codigo $LASTEXITCODE" }

Get-ChildItem $Destino -Filter 'agua_db_*.sql' |
    Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-$Dias) } |
    Remove-Item -Force
