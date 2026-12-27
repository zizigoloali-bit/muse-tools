@echo off
setlocal
cd /d "%~dp0"
title Safe Find Skills
where python >nul 2>nul
if errorlevel 1 winget install --id Python.Python.3.12 -e --accept-package-agreements --accept-source-agreements
if "%~1"=="" (
  set /p QUERY=What capability do you need? 
) else (
  set QUERY=%*
)
echo Searching installed skills first, then public GitHub (read-only)...
python -u find_skills.py search %QUERY%
echo Exit code: %ERRORLEVEL%
echo Report: find-skills-report-fa.md
pause
