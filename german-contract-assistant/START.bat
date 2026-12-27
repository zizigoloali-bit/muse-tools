@echo off
setlocal
cd /d "%~dp0"
title German Contract Assistant
where python >nul 2>nul
if errorlevel 1 winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if "%~1"=="" (
  echo Drag a German contract TXT or PDF onto this file.
  echo Or run: START.bat --draft kuendigung
  pause
  exit /b 1
)
python -u contract_assistant.py %*
echo Exit code: %ERRORLEVEL%
pause
