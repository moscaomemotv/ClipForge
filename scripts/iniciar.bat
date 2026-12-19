@echo off
title ClipForge
cd /d "%~dp0..\backend"
rem recompila a interface para pegar atualizacoes (rapido; se falhar, usa a versao anterior)
if exist "..\frontend\node_modules" (
  pushd ..\frontend
  call npm run build >nul 2>&1 || echo Aviso: nao consegui recompilar a interface, usando a versao anterior.
  popd
)
if not exist "..\frontend\dist\index.html" (
  echo O frontend ainda nao foi compilado. Rode scripts\instalar.bat primeiro.
  pause
  exit /b 1
)
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start http://127.0.0.1:8000"
uv run python -m app.main
pause
