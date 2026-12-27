@echo off
setlocal
cd /d "%~dp0"
title PC Maintenance
where python >nul 2>nul
if errorlevel 1 winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if "%~1"=="" (
  python -u pc_maintenance.py report "%USERPROFILE%\Downloads"
) else (
  python -u pc_maintenance.py %*
)
echo Exit code: %ERRORLEVEL%
pause
