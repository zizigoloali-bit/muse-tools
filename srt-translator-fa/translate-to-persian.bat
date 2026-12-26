@echo off
setlocal
title SRT English to Persian
echo [1/4] Checking input file...
if "%~1"=="" (echo Drag an English SRT file onto this file. & pause & exit /b 1)
echo Input: %~1
echo [2/4] Checking Ollama...
set "OLLAMA=ollama"
where ollama >nul 2>nul
if errorlevel 1 if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
if "%OLLAMA%"=="ollama" (
  where ollama >nul 2>nul
  if errorlevel 1 (
  echo Installing Ollama...
  winget install --id Ollama.Ollama -e --accept-package-agreements --accept-source-agreements
  )
)
if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
curl -s http://127.0.0.1:11434/api/version >nul 2>nul
if errorlevel 1 (
  echo Starting Ollama server...
  start "Ollama Server" /min "%OLLAMA%" serve
  timeout /t 5 /nobreak >nul
)
if "%OLLAMA_MODEL%"=="" set OLLAMA_MODEL=qwen3:14b
echo [3/4] Checking %OLLAMA_MODEL% model...
"%OLLAMA%" list | findstr /C:"%OLLAMA_MODEL%" >nul
if errorlevel 1 "%OLLAMA%" pull %OLLAMA_MODEL%
echo [4/4] Translating. Progress will appear below...
python -u "%~dp0translate_srt.py" "%~1"
echo Exit code: %ERRORLEVEL%
pause
