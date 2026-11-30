# Instalador del Sistema de Cobro de Agua para Windows 10/11.
#
# Instala, sin necesitar internet, todo lo que va en la carpeta del instalador:
#   - Python 3.12 (instalador oficial firmado)        programas\python-3.12.*-amd64.exe
#   - MySQL 8.4 como servicio de Windows (ZIP oficial) programas\mysql-8.4.*-winx64.zip
#   - Las librerias de Python                          paquetes\*.whl
# y deja el sistema arrancando solo con Windows, con respaldo diario automatico.
#
# Se ejecuta desde instalar.bat (clic derecho > Ejecutar como administrador).

param(
    [string]$Root = 'C:\CobroAgua',
    [int]$AppPort = 8000,
    [int]$MySqlPort = 3306,
    [switch]$Demo,          # carga los datos de ejemplo ficticios (para probar)
    [switch]$Unattended     # sin preguntas: toma los datos de variables COBRO_* (pruebas)
)

. (Join-Path $PSScriptRoot 'comun.ps1')

$Installer = Split-Path $PSScriptRoot -Parent          # carpeta instalador\
$Repo      = Split-Path $Installer -Parent             # carpeta del proyecto
$Programs  = Join-Path $Installer 'programas'
$Packages  = Join-Path $Installer 'paquetes'
$P = Get-CobroPaths $Root

function Ask([string]$Question, [string]$Default = '') {
    if ($Unattended) { return $Default }
    $suffix = if ($Default) { " [$Default]" } else { '' }
    $answer = Read-Host "$Question$suffix"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $Default }
    return $answer.Trim()
}

function Ask-Password {
    if ($Unattended) { return $env:COBRO_ADMIN_PASSWORD }
    while ($true) {
        $first = Read-Host 'Contrasena del administrador (minimo 8 caracteres)' -AsSecureString
        $second = Read-Host 'Repite la contrasena' -AsSecureString
        $a = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($first))
        $b = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($second))
        if ($a -ne $b) { Write-Warn 'Las contrasenas no coinciden.'; continue }
        if ($a.Length -lt 8) { Write-Warn 'Debe tener al menos 8 caracteres.'; continue }
        return $a
    }
}

function Find-File([string]$Folder, [string]$Pattern) {
    if (-not (Test-Path $Folder)) { return $null }
    return Get-ChildItem -Path $Folder -Filter $Pattern -File | Sort-Object Name -Descending | Select-Object -First 1
}

function Find-Python312 {
    $candidates = @(
        (Join-Path $env:ProgramFiles 'Python312\python.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe')
    )
    foreach ($candidate in $candidates) { if (Test-Path $candidate) { return $candidate } }
    return $null
}

# ---------------------------------------------------------------------------
Assert-Admin
Write-Host ''
Write-Host '  SISTEMA DE COBRO DE AGUA POTABLE - Instalacion' -ForegroundColor White
Write-Host "  Se instalara en $Root" -ForegroundColor Gray

if ((Test-Path $P.Datos) -or (Get-Service $ServiceName -ErrorAction SilentlyContinue)) {
    throw "Ya hay una instalacion en $Root. Para actualizarla usa actualizar.bat; para quitarla, desinstalar.bat."
}

# --- 1. Datos de la comision -------------------------------------------------
Write-Step '1/9 Datos de la comision'
$committee = Ask 'Nombre de la comision' ($(if ($env:COBRO_COMMITTEE) { $env:COBRO_COMMITTEE } else { 'Comision de Agua Potable' }))
$place     = Ask 'Localidad y municipio' ($(if ($env:COBRO_PLACE) { $env:COBRO_PLACE } else { 'Localidad de Ejemplo' }))
$adminUser = Ask 'Usuario del administrador' 'admin'
$adminName = Ask 'Nombre completo del administrador' 'Administrador'
$adminPass = Ask-Password
if (-not $adminPass -or $adminPass.Length -lt 8) { throw 'Falta la contrasena del administrador (minimo 8 caracteres).' }
$allowLan  = (Ask 'Permitir que otras computadoras de la oficina usen el sistema? (S/N)' 'N') -match '^[sS]'
$copyDir   = Ask 'Carpeta extra para copiar los respaldos (USB o Google Drive; vacio = ninguna)' ''

# --- 2. Verificar archivos del instalador -------------------------------------
Write-Step '2/9 Revisando los archivos del instalador'
$mysqlZip = Find-File $Programs 'mysql-8.4.*-winx64.zip'
if (-not $mysqlZip) { throw "Falta el ZIP de MySQL en $Programs. Corre preparar_usb.bat en una PC con internet." }
$wheels = @(Get-ChildItem -Path $Packages -Filter '*.whl' -ErrorAction SilentlyContinue)
if ($wheels.Count -eq 0) { throw "Faltan las librerias en $Packages. Corre preparar_usb.bat en una PC con internet." }
Write-Ok "MySQL: $($mysqlZip.Name)"
Write-Ok "Librerias de Python: $($wheels.Count) paquetes"

# --- 3. Python 3.12 ------------------------------------------------------------
Write-Step '3/9 Python 3.12'
$python = Find-Python312
if ($python) {
    Write-Ok "Ya instalado: $python"
} else {
    $pyInstaller = Find-File $Programs 'python-3.12.*-amd64.exe'
    if (-not $pyInstaller) { throw "Falta el instalador de Python en $Programs. Corre preparar_usb.bat." }
    Test-Signature $pyInstaller.FullName 'Python Software Foundation'
    Write-Note "Instalando $($pyInstaller.Name) (puede tardar un par de minutos)..."
    $process = Start-Process -FilePath $pyInstaller.FullName -Wait -PassThru -ArgumentList @(
        '/quiet', 'InstallAllUsers=1', 'PrependPath=0', 'Include_test=0', 'Include_doc=0', 'Include_launcher=1')
    if ($process.ExitCode -ne 0) { throw "El instalador de Python termino con codigo $($process.ExitCode)." }
    $python = Find-Python312
    if (-not $python) { throw 'Python se instalo pero no se encontro python.exe.' }
    Write-Ok "Instalado: $python"
}

# --- 4. Carpetas y archivos del sistema -----------------------------------------
Write-Step "4/9 Copiando el sistema a $Root"
foreach ($dir in @($P.Root, $P.Sistema, $P.Config, $P.Logs, $P.Respaldos, $P.Scripts)) {
    New-Item -ItemType Directory -Force $dir | Out-Null
}
Protect-Folder $P.Root
Copy-Item -Recurse -Force (Join-Path $Repo 'app') $P.Sistema
Copy-Item -Recurse -Force (Join-Path $Repo 'db') $P.Sistema
Copy-Item -Force (Join-Path $Repo 'serve.py'), (Join-Path $Repo 'requirements.txt') $P.Sistema
Copy-Item -Force (Join-Path $PSScriptRoot '*.ps1') $P.Scripts
Write-Ok 'Listo'

# --- 5. MySQL como servicio ------------------------------------------------------
Write-Step '5/9 MySQL 8.4 (servicio de Windows)'
Write-Note 'Descomprimiendo MySQL...'
Add-Type -AssemblyName System.IO.Compression.FileSystem
$tmp = Join-Path $P.Root ('tmp-' + (New-Secret 4))
[IO.Compression.ZipFile]::ExtractToDirectory($mysqlZip.FullName, $tmp)
$inner = Get-ChildItem $tmp -Directory | Select-Object -First 1
Move-Item $inner.FullName $P.MySql
Remove-Item $tmp -Recurse -Force
$mysqld = Join-Path $P.MySqlBin 'mysqld.exe'
Test-Signature $mysqld 'Oracle'

# MySQL necesita el "Visual C++ Redistributable"; si falta, se instala desde programas\
$previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
& $mysqld --version 2>&1 | Out-Null; $code = $LASTEXITCODE
$ErrorActionPreference = $previous
if ($code -ne 0) {
    $vc = Find-File $Programs 'vc_redist.x64.exe'
    if (-not $vc) { throw 'MySQL necesita Microsoft Visual C++ Redistributable. Falta programas\vc_redist.x64.exe.' }
    Test-Signature $vc.FullName 'Microsoft'
    Write-Note 'Instalando Microsoft Visual C++ Redistributable...'
    $process = Start-Process -FilePath $vc.FullName -Wait -PassThru -ArgumentList '/install', '/quiet', '/norestart'
    if ($process.ExitCode -notin 0, 1638, 3010) { throw "vc_redist termino con codigo $($process.ExitCode)." }
}

$forward = { param($path) $path -replace '\\', '/' }
$myIni = @"
[mysqld]
basedir=$(& $forward $P.MySql)
datadir=$(& $forward $P.Datos)
port=$MySqlPort
# Solo esta PC puede conectarse a la base de datos; las demas usan el sistema web.
bind-address=127.0.0.1
mysqlx=OFF
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
max_connections=50
log-error=$(& $forward (Join-Path $P.Logs 'mysql-error.log'))

[client]
port=$MySqlPort
host=127.0.0.1
"@
Write-Utf8NoBom $P.MyIni $myIni

Write-Note 'Creando la base de datos inicial...'
Invoke-Native $mysqld @("--defaults-file=$($P.MyIni)", '--initialize-insecure') -Quiet
Invoke-Native $mysqld @('--install', $ServiceName, "--defaults-file=$($P.MyIni)") -Quiet
Set-Service -Name $ServiceName -StartupType Automatic
Start-Service $ServiceName
Wait-MySql $P @('--user=root', '--skip-password', "--port=$MySqlPort", '--host=127.0.0.1')
Write-Ok "Servicio $ServiceName en marcha (puerto $MySqlPort, solo local)"

# --- 6. Usuarios y tablas de MySQL --------------------------------------------------
Write-Step '6/9 Base de datos agua_db'
$rootPass = New-Secret 18
$appPass  = New-Secret 18
$setup = Join-Path $P.Config 'setup.sql'
Write-Utf8NoBom $setup @"
ALTER USER 'root'@'localhost' IDENTIFIED BY '$rootPass';
CREATE DATABASE agua_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'agua_app'@'%' IDENTIFIED BY '$appPass';
GRANT ALL PRIVILEGES ON agua_db.* TO 'agua_app'@'%';
FLUSH PRIVILEGES;
"@
$noPass = Join-Path $P.Config 'nopass.cnf'
Write-Utf8NoBom $noPass "[client]`r`nuser=root`r`npassword=`r`nhost=localhost`r`nport=$MySqlPort`r`n"
try {
    Invoke-MySqlFile $P $noPass $setup
} finally {
    Remove-Item $setup, $noPass -Force -ErrorAction SilentlyContinue
}
Write-Utf8NoBom $P.RootCnf "[client]`r`nuser=root`r`npassword=$rootPass`r`nhost=127.0.0.1`r`nport=$MySqlPort`r`n"
Write-Utf8NoBom $P.AppCnf  "[client]`r`nuser=agua_app`r`npassword=$appPass`r`nhost=127.0.0.1`r`nport=$MySqlPort`r`n"

# Un solo usuario 'agua_app'@'%' (MySQL solo escucha en 127.0.0.1, asi que no
# entra nadie de fuera). Las tablas se crean con ese usuario para que la vista
# quede con DEFINER=agua_app@% y los respaldos se restauren sin usar root.
$sql = Join-Path $P.Sistema 'db'
Invoke-MySqlFile $P $P.AppCnf (Join-Path $sql 'schema.sql') 'agua_db'
Invoke-MySqlFile $P $P.AppCnf (Join-Path $sql 'base.sql') 'agua_db'
if ($Demo) {
    Invoke-MySqlFile $P $P.AppCnf (Join-Path $sql 'seed.sql') 'agua_db'
    Write-Warn 'Se cargaron los DATOS DE EJEMPLO (ficticios). No uses esta instalacion para cobrar.'
}
Write-Ok 'Tablas creadas; contrasenas de MySQL guardadas en la carpeta config (solo administradores)'

# --- 7. Entorno de Python y configuracion ---------------------------------------------
Write-Step '7/9 Librerias de Python (sin internet)'
Invoke-Native $python @('-m', 'venv', $P.Venv) -Quiet
Invoke-Native $P.Python @('-m', 'pip', 'install', '--no-index', '--find-links', $Packages,
                          '-r', (Join-Path $P.Sistema 'requirements.txt'), '--disable-pip-version-check', '-q')
$envText = @"
SECRET_KEY=$(New-Secret 32)
FLASK_DEBUG=0
COMMITTEE_NAME=$committee
COMMITTEE_PLACE=$place
DB_HOST=127.0.0.1
DB_PORT=$MySqlPort
DB_NAME=agua_db
DB_USER=agua_app
DB_PASSWORD=$appPass
APP_HOST=$(if ($allowLan) { '0.0.0.0' } else { '127.0.0.1' })
APP_PORT=$AppPort
LOG_DIR=$($P.Logs)
MYSQL_BIN=$($P.MySqlBin)
BACKUP_DIR=$($P.Respaldos)
BACKUP_COPY_DIR=$copyDir
BACKUP_KEEP=30
"@
Write-Utf8NoBom $P.EnvFile $envText

$env:ADMIN_PASSWORD = $adminPass
try {
    Push-Location $P.Sistema
    Invoke-Native $P.Python @('-m', 'flask', '--app', 'app', 'create-admin',
                              '--username', $adminUser, '--full-name', $adminName)
} finally {
    Pop-Location
    Remove-Item Env:\ADMIN_PASSWORD -ErrorAction SilentlyContinue
}

# --- 8. Arranque automatico y respaldo diario -----------------------------------------
Write-Step '8/9 Arranque automatico y respaldo diario'
$principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
$serverSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew
$serverAction = New-ScheduledTaskAction -Execute $P.Pythonw -Argument "`"$(Join-Path $P.Sistema 'serve.py')`"" -WorkingDirectory $P.Sistema
Register-ScheduledTask -TaskPath $TaskPath -TaskName $TaskServer -Action $serverAction `
    -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $principal -Settings $serverSettings `
    -Description 'Servidor del Sistema de Cobro de Agua (arranca con Windows).' -Force | Out-Null

$backupAction = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument (
    "-NoProfile -ExecutionPolicy Bypass -File `"$(Join-Path $P.Scripts 'respaldo.ps1')`" -Root `"$Root`"")
$backupSettings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskPath $TaskPath -TaskName $TaskBackup -Action $backupAction `
    -Trigger (New-ScheduledTaskTrigger -Daily -At '21:00') -Principal $principal -Settings $backupSettings `
    -Description 'Respaldo diario de la base de datos (si la PC estaba apagada, se hace al encenderla).' -Force | Out-Null

Start-CobroServer
Write-Ok 'El sistema arranca solo al encender la PC; respaldo todos los dias a las 21:00'

# --- 9. Acceso directo y red local ------------------------------------------------------
Write-Step '9/9 Acceso directo'
Write-Utf8NoBom $ShortcutPath "[InternetShortcut]`r`nURL=http://localhost:$AppPort/`r`n"
Write-Ok "Icono 'Cobro de Agua' en el escritorio"
if ($allowLan) {
    New-NetFirewallRule -DisplayName $FirewallRuleName -Direction Inbound -Protocol TCP `
        -LocalPort $AppPort -Profile Private -Action Allow | Out-Null
    $ips = Get-NetIPAddress -AddressFamily IPv4 -PrefixOrigin Dhcp, Manual -ErrorAction SilentlyContinue |
        Where-Object { $_.IPAddress -notlike '169.254.*' } | Select-Object -ExpandProperty IPAddress
    Write-Ok "Otras PCs de la oficina entran con: $(($ips | ForEach-Object { "http://${_}:$AppPort" }) -join '  o  ')"
    Write-Note 'La red de Windows debe estar marcada como "Privada".'
}

# Comprobacion final: el sistema debe responder
$ok = $false
for ($i = 0; $i -lt 30 -and -not $ok; $i++) {
    Start-Sleep -Seconds 1
    try { $ok = (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$AppPort/login" -TimeoutSec 3).StatusCode -eq 200 } catch { }
}
try {
    & (Join-Path $P.Scripts 'respaldo.ps1') -Root $Root -Label 'instalacion' | Out-Null
    Write-Ok 'Primer respaldo creado'
} catch {
    Write-Warn "No se pudo crear el primer respaldo: $_"
}

Write-Host ''
if ($ok) {
    Write-Host '  INSTALACION TERMINADA' -ForegroundColor Green
    Write-Host "  Abre el icono 'Cobro de Agua' del escritorio o entra a http://localhost:$AppPort"
    Write-Host "  Usuario: $adminUser"
} else {
    Write-Warn "El sistema se instalo pero no respondio todavia. Revisa $($P.Logs)\servidor.log"
}
Write-Host "  La contrasena de root de MySQL esta en $($P.RootCnf). Guardala en un lugar seguro."
