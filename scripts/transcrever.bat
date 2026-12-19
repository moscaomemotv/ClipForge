@echo off
rem Uso: arraste um video em cima deste arquivo (gera <video>.words.json ao lado)
cd /d "%~dp0..\backend"
uv run python -m app.core.transcribe "%~1" %2
pause
