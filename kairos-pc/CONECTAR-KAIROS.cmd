@echo off
setlocal
cd /d "%~dp0"
if not exist "KairosPC.exe" (
  echo Falta KairosPC.exe. Extraiga todos los archivos del paquete.
  pause
  exit /b 1
)
"%~dp0KairosPC.exe"
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" echo Conexion no confirmada. Informe el mensaje sin compartir credenciales.
pause
exit /b %RC%
