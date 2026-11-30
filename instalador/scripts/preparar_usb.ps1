# Se corre UNA vez en una PC con internet (la tuya) para dejar la carpeta del
# instalador lista para usarse sin internet en la presidencia:
#   programas\  -> instaladores oficiales de Python, MySQL y Visual C++ (con firma verificada)
#   paquetes\   -> librerias de Python para Windows 64 bits / Python 3.12

param(
    [string]$PythonVersion = '3.12.10',
    [string]$MySqlVersion = '8.4.5',
    [switch]$Yes    # no pedir confirmacion antes de descargar
)

. (Join-Path $PSScriptRoot 'comun.ps1')
$Installer = Split-Path $PSScriptRoot -Parent
$Repo = Split-Path $Installer -Parent
$Programs = Join-Path $Installer 'programas'
$Packages = Join-Path $Installer 'paquetes'
New-Item -ItemType Directory -Force $Programs, $Packages | Out-Null

# Solo fuentes oficiales: python.org, Oracle (MySQL) y Microsoft.
$downloads = @(
    @{ File = "python-$PythonVersion-amd64.exe"; Size = '~25 MB'; Publisher = 'Python Software Foundation'
       Url = "https://www.python.org/ftp/python/$PythonVersion/python-$PythonVersion-amd64.exe" },
    @{ File = "mysql-$MySqlVersion-winx64.zip"; Size = '~250 MB'; Publisher = 'Oracle'
       Url = "https://downloads.mysql.com/archives/get/p/23/file/mysql-$MySqlVersion-winx64.zip" },
    @{ File = 'vc_redist.x64.exe'; Size = '~25 MB'; Publisher = 'Microsoft'
       Url = 'https://aka.ms/vs/17/release/vc_redist.x64.exe' }
)
$missing = @($downloads | Where-Object { -not (Test-Path (Join-Path $Programs $_.File)) })

Write-Step 'Programas'
if ($missing.Count -gt 0) {
    $missing | ForEach-Object { Write-Note "$($_.File) ($($_.Size)) desde $($_.Url)" }
    if (-not $Yes -and (Read-Host 'Descargar estos archivos? (S/N)') -notmatch '^[sS]') { throw 'Cancelado.' }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    $ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest es muy lento con la barra de progreso
    foreach ($item in $missing) {
        $target = Join-Path $Programs $item.File
        Write-Note "Descargando $($item.File)..."
        Invoke-WebRequest -UseBasicParsing -Uri $item.Url -OutFile "$target.part"
        Move-Item "$target.part" $target -Force
    }
}
# Verificar firmas (el ZIP de MySQL no se firma; se revisa mysqld.exe al instalar)
foreach ($item in $downloads) {
    $path = Join-Path $Programs $item.File
    if ($path -like '*.exe') { Test-Signature $path $item.Publisher }
    Write-Ok "$($item.File) listo"
}

Write-Step 'Librerias de Python (Windows 64 bits, Python 3.12)'
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { $python = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $python) { throw 'Se necesita Python en esta PC para descargar las librerias.' }
Invoke-Native $python @('-m', 'pip', 'download', '-r', (Join-Path $Repo 'requirements.txt'),
                        '-d', $Packages, '--platform', 'win_amd64', '--python-version', '3.12',
                        '--implementation', 'cp', '--only-binary=:all:', '--disable-pip-version-check', '-q')
$count = @(Get-ChildItem $Packages -Filter '*.whl').Count
Write-Ok "$count paquetes en $Packages"

Write-Host ''
Write-Host '  Carpeta lista. Copia la carpeta COMPLETA del proyecto a una USB.' -ForegroundColor Green
Write-Host '  En la PC de la presidencia: clic derecho en instalador\instalar.bat > Ejecutar como administrador.'
