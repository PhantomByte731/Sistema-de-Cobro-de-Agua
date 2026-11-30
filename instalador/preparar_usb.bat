@echo off
rem Descarga lo necesario para instalar sin internet (correr en una PC con internet).
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\preparar_usb.ps1" %*
set CODE=%ERRORLEVEL%
echo.
pause
exit /b %CODE%
