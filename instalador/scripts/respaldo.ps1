# Respaldo de la base de datos agua_db.
# Lo ejecuta la tarea programada "Respaldo diario" (21:00) y tambien respaldar_ahora.bat.
# Guarda un .zip en C:\CobroAgua\respaldos, conserva los ultimos BACKUP_KEEP (30)
# y, si BACKUP_COPY_DIR esta configurado y disponible (USB, Google Drive), deja una copia ahi.

param(
    [string]$Root = 'C:\CobroAgua',
    [string]$Label = 'diario'
)

. (Join-Path $PSScriptRoot 'comun.ps1')
$P = Get-CobroPaths $Root
$cfg = Read-EnvFile $P.EnvFile
$keep = 30
if ($cfg.ContainsKey('BACKUP_KEEP') -and $cfg['BACKUP_KEEP'] -match '^\d+$') { $keep = [int]$cfg['BACKUP_KEEP'] }

function Remove-OldBackups([string]$Folder) {
    Get-ChildItem -Path $Folder -Filter 'agua_db_*.zip' -File |
        Sort-Object LastWriteTime -Descending | Select-Object -Skip $keep |
        Remove-Item -Force
}

$name = 'agua_db_{0:yyyy-MM-dd_HHmmss}_{1}' -f (Get-Date), $Label
$sqlFile = Join-Path $P.Respaldos "$name.sql"
$zipFile = Join-Path $P.Respaldos "$name.zip"

try {
    Invoke-Native (Join-Path $P.MySqlBin 'mysqldump.exe') @(
        "--defaults-extra-file=$($P.AppCnf)", '--single-transaction', '--no-tablespaces',
        '--set-gtid-purged=OFF', '--default-character-set=utf8mb4', "--result-file=$sqlFile", 'agua_db'
    ) -Quiet
    # Un respaldo incompleto no termina con esta linea
    $tail = Get-Content $sqlFile -Tail 1
    if ($tail -notlike '-- Dump completed*') { throw 'El archivo de respaldo quedo incompleto.' }

    Compress-Archive -Path $sqlFile -DestinationPath $zipFile -Force
    Remove-Item $sqlFile -Force
    Remove-OldBackups $P.Respaldos
    $size = '{0:N0} KB' -f ((Get-Item $zipFile).Length / 1KB)
    Write-Log $P 'respaldos.log' "OK $name.zip ($size)"

    $copyDir = $cfg['BACKUP_COPY_DIR']
    if ($copyDir) {
        $drive = $null
        try { $drive = Split-Path -Qualifier $copyDir } catch { }   # p. ej. \\servidor\carpeta no tiene letra
        if ((-not $drive) -or (Test-Path "$drive\")) {
            New-Item -ItemType Directory -Force $copyDir | Out-Null
            Copy-Item $zipFile $copyDir -Force
            Remove-OldBackups $copyDir
            Write-Log $P 'respaldos.log' "Copia en $copyDir"
        } else {
            Write-Log $P 'respaldos.log' "AVISO: $copyDir no esta disponible (USB desconectada); solo se guardo en $($P.Respaldos)"
        }
    }
    Write-Output $zipFile
} catch {
    Remove-Item $sqlFile -Force -ErrorAction SilentlyContinue
    Write-Log $P 'respaldos.log' "ERROR $name : $_"
    throw
}
