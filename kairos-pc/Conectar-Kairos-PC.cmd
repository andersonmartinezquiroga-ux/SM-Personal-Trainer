@echo off
setlocal
cd /d "%~dp0"
if not defined LOCALAPPDATA goto missing
set "mode="
if not exist "%LOCALAPPDATA%\SJM\KairosPC\device-id.txt" set "mode=--enroll"
echo KAIRÓS PC - Conexion de presencia, sin control remoto.
choice /C SN /N /M "Autoriza conectar este PC a su cuenta SJM? [S/N] "
if errorlevel 2 exit /b 2
if not errorlevel 1 exit /b 2
where py >nul 2>nul
if errorlevel 1 goto usepython
py -3 pc_heartbeat.py --consent %mode%
goto done
:usepython
where python >nul 2>nul
if errorlevel 1 goto missing
python pc_heartbeat.py --consent %mode%
goto done
:missing
echo Se requiere Python 3 instalado y una sesion de Windows.
:done
pause
endlocal
