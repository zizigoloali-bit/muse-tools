@echo off
setlocal
cd /d "%~dp0"
title PC Health Check
echo PC Health Check - read only by default
echo.
echo Optional admin scans: SFC verify, DISM ScanHealth, CHKDSK read-only.
echo They scan only and never repair or delete automatically.
set /p ADMIN=Run optional admin scans? Type Y only if this window is Run as administrator [N]: 
if /I "%ADMIN%"=="Y" (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc_health_check.ps1" -AdminChecks
) else (
  powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc_health_check.ps1"
)
set CODE=%ERRORLEVEL%
echo.
echo Exit code: %CODE%
echo Reports are in the reports folder.
pause
exit /b %CODE%
