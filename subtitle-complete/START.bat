@echo off
setlocal
cd /d "%~dp0"
title Complete Subtitle Tool
where python >nul 2>nul
if errorlevel 1 (
  echo Python not found. Installing Python 3.12...
  winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
)
if "%~1"=="" (
  python -u subtitle_tool.py
) else (
  python -u subtitle_tool.py %*
)
echo.
echo Exit code: %ERRORLEVEL%
echo Log: subtitle-tool.log
pause
