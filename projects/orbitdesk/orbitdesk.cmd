@echo off
title OrbitDesk Starter
setlocal
set "BASE=%~dp0"
if "%BASE:~-1%"=="\" set "BASE=%BASE:~0,-1%"
cd /d "%BASE%"

:: 1. Verwaiste Alt-Prozesse beenden
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command ^
  "Get-CimInstance Win32_Process | Where-Object { ($_.Name -match 'master-(schalter|leiste)') -or ($_.Name -match 'python' -and $_.CommandLine -match '(master_schalter|orbitdesk)\.(uebersicht|leiste|cli\s+web\b)') } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }" >nul 2>&1

:: 2. Lock-Dateien aufraeumen
del /F /Q "%USERPROFILE%\.master-schalter\uebersicht.lock" >nul 2>&1
del /F /Q "%USERPROFILE%\.master-schalter\leiste.lock" >nul 2>&1

:: 3. Taskleisten-Dienst (Tray) starten
start "" "%BASE%\.venv\Scripts\pythonw.exe" -m orbitdesk.leiste

:: 4. OrbitDesk Web im eigenen App-Fenster oeffnen (ein offenes kommt nach vorn)
start "" "%BASE%\.venv\Scripts\pythonw.exe" -m orbitdesk.leitwarte_start
endlocal
