@echo off
title ClipForge
cd /d "%~dp0..\backend"
if not exist "..\frontend\dist\index.html" (
  echo O frontend ainda nao foi compilado. Rode scripts\instalar.bat primeiro.
  pause
  exit /b 1
)
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:8000"
uv run python -m app.main
pause
