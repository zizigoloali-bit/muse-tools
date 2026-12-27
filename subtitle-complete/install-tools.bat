@echo off
setlocal
cd /d "%~dp0"
echo Installing professional subtitle tools...
echo.

winget install --id Nikse.SubtitleEdit -e --accept-package-agreements --accept-source-agreements
winget install --id MoritzBunkus.MKVToolNix -e --accept-package-agreements --accept-source-agreements
winget install --id tesseract-ocr.tesseract -e --accept-package-agreements --accept-source-agreements

set "VENV_DIR=%LOCALAPPDATA%\MuseSubtitleAI\professional-venv"
if not exist "%VENV_DIR%\Scripts\python.exe" (
  python -m venv "%VENV_DIR%"
  if errorlevel 1 goto :failed
)
"%VENV_DIR%\Scripts\python.exe" -m pip install --upgrade pip
"%VENV_DIR%\Scripts\python.exe" -m pip install ffsubsync pgsrip
if errorlevel 1 goto :failed

powershell -NoProfile -ExecutionPolicy Bypass -Command "$base=Join-Path $env:LOCALAPPDATA 'MuseSubtitleAI\alass'; New-Item -ItemType Directory -Force -Path $base | Out-Null; if (-not (Get-ChildItem -Path $base -Recurse -Filter alass.bat -ErrorAction SilentlyContinue)) { $release=Invoke-RestMethod 'https://api.github.com/repos/kaegi/alass/releases/latest'; $asset=$release.assets | Where-Object { $_.name -match 'windows64.*\.zip$' } | Select-Object -First 1; if (-not $asset) { throw 'alass Windows asset not found' }; $zip=Join-Path $base $asset.name; Invoke-WebRequest $asset.browser_download_url -OutFile $zip; Expand-Archive -Force $zip $base }"
if errorlevel 1 goto :failed

echo.
echo Installation finished.
echo Tools: Subtitle Edit, alass, ffsubsync, pgsrip, MKVToolNix, Tesseract
pause
exit /b 0
:failed
echo Installation failed. Send a screenshot of this window.
pause
exit /b 1
