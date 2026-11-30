@echo off
rem Quita el sistema de esta PC (conserva los datos salvo que se indique).
setlocal
cd /d "%~dp0"
net session >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Este programa necesita permisos de administrador.
  echo   Da clic derecho en %~nx0 y elige "Ejecutar como administrador".
  echo.
  pause
  exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\desinstalar.ps1" %*
set CODE=%ERRORLEVEL%
echo.
pause
exit /b %CODE%
