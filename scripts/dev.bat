@echo off
rem Modo desenvolvimento: backend com auto-reload (porta 8000) + Vite com hot reload (porta 5173)
title ClipForge DEV
cd /d "%~dp0.."
start "ClipForge API" cmd /k "cd backend && uv run uvicorn app.main:app --reload --port 8000"
start "ClipForge UI" cmd /k "cd frontend && npm run dev"
timeout /t 5 /nobreak >nul
start http://localhost:5173
