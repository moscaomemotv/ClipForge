@echo off
rem Uso: arraste um video de referencia em cima deste arquivo.
rem Gera frames + folha de contato em data\referencias\<nome> para clonar o estilo num template.
cd /d "%~dp0..\backend"
uv run python -m app.tools.referencia "%~1" %2 %3 %4
pause
