# Actualiza el sistema a la version de esta carpeta sin tocar los datos.
#   1. Respaldo de seguridad   2. Detiene el sistema   3. Copia el codigo nuevo
#   4. Instala librerias        5. Aplica cambios a la base (db\migrations)   6. Arranca

param([string]$Root = 'C:\CobroAgua')

. (Join-Path $PSScriptRoot 'comun.ps1')
Assert-Admin
$Installer = Split-Path $PSScriptRoot -Parent
$Repo = Split-Path $Installer -Parent
$P = Get-CobroPaths $Root
if (-not (Test-Path $P.EnvFile)) { throw "No hay una instalacion en $Root. Usa instalar.bat." }
$cfg = Read-EnvFile $P.EnvFile

Write-Step '1/6 Respaldo de seguridad'
$backup = & (Join-Path $P.Scripts 'respaldo.ps1') -Root $Root -Label 'antes-de-actualizar'
Write-Ok "Guardado: $(Split-Path $backup -Leaf)"

Write-Step '2/6 Deteniendo el sistema'
Stop-CobroServer
Write-Ok 'Detenido'

Write-Step '3/6 Copiando la version nueva'
Remove-Item (Join-Path $P.Sistema 'app'), (Join-Path $P.Sistema 'db') -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item -Recurse -Force (Join-Path $Repo 'app'), (Join-Path $Repo 'db') $P.Sistema
Copy-Item -Force (Join-Path $Repo 'serve.py'), (Join-Path $Repo 'requirements.txt') $P.Sistema
Copy-Item -Force (Join-Path $PSScriptRoot '*.ps1') $P.Scripts
Write-Ok 'Codigo actualizado (el archivo .env y los datos no se tocan)'

Write-Step '4/6 Librerias de Python'
$packages = Join-Path $Installer 'paquetes'
$pipArgs = @('-m', 'pip', 'install', '-r', (Join-Path $P.Sistema 'requirements.txt'), '--disable-pip-version-check', '-q')
if (Test-Path (Join-Path $packages '*.whl')) { $pipArgs += @('--no-index', '--find-links', $packages) }
Invoke-Native $P.Python $pipArgs

Write-Step '5/6 Cambios en la base de datos'
# Cada archivo db\migrations\NNN_descripcion.sql se aplica una sola vez y queda
# anotado en la tabla schema_migrations.
$mysql = Join-Path $P.MySqlBin 'mysql.exe'
$base = @("--defaults-extra-file=$($P.AppCnf)", '--default-character-set=utf8mb4', '-N', '-B')
Invoke-Native $mysql ($base + @('-e', 'CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(100) PRIMARY KEY, applied_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP)', 'agua_db')) -Quiet
$previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
$applied = @(& $mysql @($base + @('-e', 'SELECT version FROM schema_migrations', 'agua_db')) 2>$null)
$ErrorActionPreference = $previous
$migrations = Join-Path $P.Sistema 'db\migrations'
$pending = @()
if (Test-Path $migrations) {
    $pending = @(Get-ChildItem $migrations -Filter '*.sql' | Sort-Object Name | Where-Object { $applied -notcontains $_.BaseName })
}
foreach ($migration in $pending) {
    Invoke-MySqlFile $P $P.AppCnf $migration.FullName 'agua_db'
    Invoke-Native $mysql ($base + @('-e', "INSERT INTO schema_migrations (version) VALUES ('$($migration.BaseName)')", 'agua_db')) -Quiet
    Write-Ok "Aplicado: $($migration.Name)"
}
if ($pending.Count -eq 0) { Write-Ok 'No hay cambios pendientes' }

Write-Step '6/6 Arrancando'
Start-CobroServer
$port = $cfg['APP_PORT']
$ok = $false
for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
    Start-Sleep -Seconds 1
    try { $ok = (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$port/login" -TimeoutSec 3).StatusCode -eq 200 } catch { }
}
if ($ok) { Write-Ok 'Actualizacion terminada; el sistema responde.' }
else { Write-Warn "El sistema no respondio. Revisa $($P.Logs)\servidor.log o restaura con restaurar.bat" }
