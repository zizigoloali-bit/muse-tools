@echo off
setlocal
cd /d "%~dp0"
title Contract and Deal Watcher
where python >nul 2>nul
if errorlevel 1 winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if "%~1"=="" (
  python -u deal_watcher.py report
) else (
  python -u deal_watcher.py %*
)
echo Exit code: %ERRORLEVEL%
pause
