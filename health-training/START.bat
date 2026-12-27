@echo off
setlocal
cd /d "%~dp0"
title Health and Training Tracker
where python >nul 2>nul
if errorlevel 1 winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if "%~1"=="" (
  set /p WEIGHT=Weight kg:
  set /p SLEEP=Sleep hours:
  set /p STEPS=Steps:
  set /p SHOULDER=Shoulder pain 0-10:
  set /p KNEE=Knee pain 0-10:
  python -u health_training.py add --weight-kg %WEIGHT% --sleep-hours %SLEEP% --steps %STEPS% --shoulder-pain-0-10 %SHOULDER% --knee-pain-0-10 %KNEE%
  python -u health_training.py report
) else (
  python -u health_training.py %*
)
echo Exit code: %ERRORLEVEL%
pause
