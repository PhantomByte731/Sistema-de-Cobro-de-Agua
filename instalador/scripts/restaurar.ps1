# Restaura la base de datos desde un respaldo .zip.
# Antes de restaurar hace un respaldo de lo que hay ahora, por si se eligio el archivo equivocado.

param(
    [string]$Root = 'C:\CobroAgua',
    [string]$File = '',     # ruta del .zip; si se omite, se elige de una lista
    [switch]$Force          # no pedir confirmacion (pruebas)
)

. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Admin
$P = Get-CobroPaths $Root

if (-not $File) {
    $backups = @(Get-ChildItem -Path $P.Respaldos -Filter 'agua_db_*.zip' -File | Sort-Object LastWriteTime -Descending)
    if ($backups.Count -eq 0) { throw "No hay respaldos en $($P.Respaldos)." }
    Write-Host ''
    Write-Host '  Respaldos disponibles (el 1 es el mas reciente):'
    $shown = [Math]::Min($backups.Count, 20)
    for ($i = 0; $i -lt $shown; $i++) {
        Write-Host ('   {0,2}. {1:dd/MM/yyyy HH:mm}  {2}' -f ($i + 1), $backups[$i].LastWriteTime, $backups[$i].Name)
    }
    $choice = Read-Host 'Numero del respaldo a restaurar'
    if ($choice -notmatch '^\d+$' -or [int]$choice -lt 1 -or [int]$choice -gt $shown) { throw 'Opcion no valida.' }
    $File = $backups[[int]$choice - 1].FullName
}
if (-not (Test-Path $File)) { throw "No existe $File" }

Write-Host ''
Write-Warn "Se reemplazaran TODOS los datos actuales por los de $(Split-Path $File -Leaf)."
if (-not $Force) {
    if ((Read-Host 'Escribe RESTAURAR para continuar') -cne 'RESTAURAR') { Write-Host 'Cancelado.'; exit 1 }
}

Write-Step 'Respaldo de seguridad de los datos actuales'
$safety = & (Join-Path $PSScriptRoot 'respaldo.ps1') -Root $Root -Label 'antes-de-restaurar'
Write-Ok "Guardado: $(Split-Path $safety -Leaf)"

Write-Step 'Restaurando'
Stop-CobroServer
$tmp = Join-Path $P.Config ('restaurar-' + (New-Secret 4))
try {
    Expand-Archive -Path $File -DestinationPath $tmp -Force
    $sql = Get-ChildItem $tmp -Filter '*.sql' | Select-Object -First 1
    if (-not $sql) { throw 'El .zip no contiene un archivo .sql.' }
    Invoke-MySqlFile $P $P.AppCnf $sql.FullName 'agua_db'
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    Start-CobroServer
}
Write-Log $P 'respaldos.log' "RESTAURADO desde $(Split-Path $File -Leaf)"
Write-Ok 'Datos restaurados y sistema en marcha.'
