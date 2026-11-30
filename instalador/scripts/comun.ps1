# Funciones compartidas por los scripts del instalador de Windows.
# Compatible con Windows PowerShell 5.1 (el que trae Windows 10 y 11).

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 2.0

$ServiceName = 'CobroAguaMySQL'
$TaskPath    = '\CobroAgua\'
$TaskServer  = 'Servidor'
$TaskBackup  = 'Respaldo diario'
$FirewallRuleName = 'Cobro de Agua (red local)'
$ShortcutPath = Join-Path $env:PUBLIC 'Desktop\Cobro de Agua.url'

function Get-CobroPaths {
    param([string]$Root = 'C:\CobroAgua')
    $p = [ordered]@{ Root = $Root }
    $p.Sistema   = Join-Path $Root 'sistema'
    $p.Venv      = Join-Path $Root 'venv'
    $p.Python    = Join-Path $Root 'venv\Scripts\python.exe'
    $p.Pythonw   = Join-Path $Root 'venv\Scripts\pythonw.exe'
    $p.MySql     = Join-Path $Root 'mysql'
    $p.MySqlBin  = Join-Path $Root 'mysql\bin'
    $p.Datos     = Join-Path $Root 'datos'
    $p.Config    = Join-Path $Root 'config'
    $p.Logs      = Join-Path $Root 'logs'
    $p.Respaldos = Join-Path $Root 'respaldos'
    $p.Scripts   = Join-Path $Root 'scripts'
    $p.MyIni     = Join-Path $Root 'config\my.ini'
    $p.AppCnf    = Join-Path $Root 'config\app.cnf'
    $p.RootCnf   = Join-Path $Root 'config\root.cnf'
    $p.EnvFile   = Join-Path $Root 'sistema\.env'
    return [pscustomobject]$p
}

function Write-Step([string]$Text) { Write-Host ''; Write-Host "==> $Text" -ForegroundColor Cyan }
function Write-Ok([string]$Text)   { Write-Host "    $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "    $Text" -ForegroundColor Gray }
function Write-Warn([string]$Text) { Write-Host "    AVISO: $Text" -ForegroundColor Yellow }

function Assert-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Este script necesita permisos de administrador. Da clic derecho en el .bat y elige "Ejecutar como administrador".'
    }
}

function New-Secret([int]$Bytes = 24) {
    $buffer = New-Object byte[] $Bytes
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($buffer)
    $rng.Dispose()
    return -join ($buffer | ForEach-Object { $_.ToString('x2') })
}

function Write-Utf8NoBom([string]$Path, [string]$Text) {
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding($false)))
}

function Read-EnvFile([string]$Path) {
    $values = @{}
    foreach ($line in [IO.File]::ReadAllLines($Path)) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)$') { $values[$Matches[1]] = $Matches[2].Trim() }
    }
    return $values
}

function Set-EnvValue([string]$Path, [string]$Key, [string]$Value) {
    $lines = [Collections.Generic.List[string]]::new()
    $found = $false
    if (Test-Path $Path) {
        foreach ($line in [IO.File]::ReadAllLines($Path)) {
            if ($line -match "^\s*$Key\s*=") { $lines.Add("$Key=$Value"); $found = $true } else { $lines.Add($line) }
        }
    }
    if (-not $found) { $lines.Add("$Key=$Value") }
    Write-Utf8NoBom $Path (($lines -join "`r`n") + "`r`n")
}

# Ejecuta un programa externo. La salida de error de programas como mysqld se
# escribe en stderr aunque no sea un error, asi que se juzga solo por el codigo de salida.
function Invoke-Native {
    param([Parameter(Mandatory)][string]$Exe, [string[]]$Arguments = @(), [switch]$Quiet)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $output = & $Exe @Arguments 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previous
    }
    if (-not $Quiet -and $output) { $output | ForEach-Object { Write-Host "      $_" -ForegroundColor DarkGray } }
    if ($code -ne 0) {
        throw "Fallo $(Split-Path $Exe -Leaf) (codigo $code): $(($output | Select-Object -Last 5) -join ' | ')"
    }
}

# Ejecuta un archivo .sql con el cliente mysql (lee el archivo directamente, en UTF-8).
function Invoke-MySqlFile {
    param($P, [string]$Cnf, [string]$File, [string]$Database = '')
    $source = 'source ' + ($File -replace '\\', '/')
    $arguments = @("--defaults-extra-file=$Cnf", '--default-character-set=utf8mb4', '-e', $source)
    if ($Database) { $arguments += $Database }
    Invoke-Native (Join-Path $P.MySqlBin 'mysql.exe') $arguments -Quiet
}

function Wait-MySql {
    param($P, [string[]]$AuthArgs, [int]$Seconds = 90)
    $mysqladmin = Join-Path $P.MySqlBin 'mysqladmin.exe'
    for ($i = 0; $i -lt $Seconds; $i++) {
        $previous = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
        & $mysqladmin @AuthArgs 'ping' 2>&1 | Out-Null
        $code = $LASTEXITCODE
        $ErrorActionPreference = $previous
        if ($code -eq 0) { return }
        Start-Sleep -Seconds 1
    }
    throw "MySQL no respondio despues de $Seconds segundos. Revisa $($P.Logs)\mysql-error.log"
}

# Deja una carpeta accesible solo para Administradores y SYSTEM (contiene datos y contrasenas).
# Se usan los SID para que funcione igual en Windows en espanol o en ingles.
function Protect-Folder([string]$Path) {
    Invoke-Native 'icacls.exe' @($Path, '/inheritance:r', '/grant:r', '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F') -Quiet
}

function Write-Log {
    param($P, [string]$Name, [string]$Text)
    if (-not (Test-Path $P.Logs)) { New-Item -ItemType Directory -Force $P.Logs | Out-Null }
    $line = '{0:yyyy-MM-dd HH:mm:ss} {1}' -f (Get-Date), $Text
    Add-Content -Path (Join-Path $P.Logs $Name) -Value $line -Encoding UTF8
}

function Stop-CobroServer {
    $task = Get-ScheduledTask -TaskPath $TaskPath -TaskName $TaskServer -ErrorAction SilentlyContinue
    if ($task) { Stop-ScheduledTask -TaskPath $TaskPath -TaskName $TaskServer -ErrorAction SilentlyContinue }
    # pythonw.exe de la carpeta del sistema (la tarea no siempre termina el proceso hijo)
    Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*serve.py*' } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

function Start-CobroServer {
    Start-ScheduledTask -TaskPath $TaskPath -TaskName $TaskServer
}

function Test-Signature([string]$File, [string]$Publisher) {
    $signature = Get-AuthenticodeSignature -FilePath $File
    if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notlike "*$Publisher*") {
        throw "La firma digital de $(Split-Path $File -Leaf) no es valida o no es de $Publisher. No se instalara."
    }
}
