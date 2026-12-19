@echo off
title ClipForge - Testes
cd /d "%~dp0..\backend"
uv run pytest -q
pause
