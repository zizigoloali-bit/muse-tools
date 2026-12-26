@echo off
setlocal
title SRT English to Persian
echo [1/4] Checking input file...
if "%~1"=="" (echo Drag an English SRT file onto this file. & pause & exit /b 1)
echo Input: %~1
echo [2/4] Checking Ollama...
where ollama >nul 2>nul
if errorlevel 1 (
  echo Installing Ollama...
  winget install --id Ollama.Ollama -e --accept-package-agreements --accept-source-agreements
)
curl -s http://127.0.0.1:11434/api/version >nul 2>nul
if errorlevel 1 (
  echo Starting Ollama server...
  start "Ollama Server" /min ollama serve
  timeout /t 5 /nobreak >nul
)
echo [3/4] Checking Qwen3 14B model...
ollama list | findstr /C:"qwen3:14b" >nul
if errorlevel 1 ollama pull qwen3:14b
echo [4/4] Translating. Progress will appear below...
python -u "%~dp0translate_srt.py" "%~1"
echo Exit code: %ERRORLEVEL%
pause
