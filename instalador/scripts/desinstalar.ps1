# Quita el sistema de la PC. Por defecto CONSERVA los datos y los respaldos;
# antes de quitar nada deja un respaldo final en el escritorio publico.

param(
    [string]$Root = 'C:\CobroAgua',
    [switch]$DeleteData,   # borra tambien C:\CobroAgua (datos y respaldos)
    [switch]$Force         # no pedir confirmacion (pruebas)
)

. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Admin
$P = Get-CobroPaths $Root

if (-not $Force) {
    Write-Warn 'Se quitara el Sistema de Cobro de Agua de esta PC.'
    if ((Read-Host 'Escribe DESINSTALAR para continuar') -cne 'DESINSTALAR') { Write-Host 'Cancelado.'; exit 1 }
    $DeleteData = (Read-Host 'Borrar tambien los datos y respaldos? (S/N) [N]') -match '^[sS]'
}

Write-Step 'Respaldo final'
$saved = Join-Path $env:PUBLIC 'Desktop\Respaldo Cobro de Agua'
try {
    if (Get-Service $ServiceName -ErrorAction SilentlyContinue) {
        $last = & (Join-Path $P.Scripts 'respaldo.ps1') -Root $Root -Label 'final'
        New-Item -ItemType Directory -Force $saved | Out-Null
        Copy-Item $last $saved -Force
        Write-Ok "Copia en $saved"
    }
} catch {
    Write-Warn "No se pudo hacer el respaldo final: $_"
    if (-not $Force -and (Read-Host 'Continuar de todos modos? (S/N) [N]') -notmatch '^[sS]') { exit 1 }
}

Write-Step 'Quitando tareas, servicio y accesos'
Stop-CobroServer
foreach ($name in @($TaskServer, $TaskBackup)) {
    Unregister-ScheduledTask -TaskPath $TaskPath -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
}
if (Get-Service $ServiceName -ErrorAction SilentlyContinue) {
    Stop-Service $ServiceName -Force
    Invoke-Native (Join-Path $P.MySqlBin 'mysqld.exe') @('--remove', $ServiceName) -Quiet
}
Get-NetFirewallRule -DisplayName $FirewallRuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
Remove-Item $ShortcutPath -Force -ErrorAction SilentlyContinue
Write-Ok 'Listo'

if ($DeleteData) {
    Write-Step "Borrando $Root"
    Remove-Item $Root -Recurse -Force
    Write-Ok 'Borrado'
} else {
    Write-Note "Los datos y respaldos se conservan en $Root (puedes borrar la carpeta a mano)."
}
Write-Note 'Python 3.12 se deja instalado; se quita desde Configuracion > Aplicaciones si ya no se usa.'
