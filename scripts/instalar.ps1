# ClipForge - instalador para Windows 10/11
# Instala uv (Python), Node.js LTS e FFmpeg via winget, depois as dependencias do projeto.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User") + ";" +
                "$env:USERPROFILE\.local\bin"
}
function Has($cmd) { return [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Step($msg) { Write-Host "`n==> $msg" -ForegroundColor Cyan }

Write-Host "  ____ _ _       _____"                     -ForegroundColor Magenta
Write-Host " / ___| (_)_ __ |  ___|__  _ __ __ _  ___"  -ForegroundColor Magenta
Write-Host "| |   | | | '_ \| |_ / _ \| '__/ _`` |/ _ \" -ForegroundColor Magenta
Write-Host "| |___| | | |_) |  _| (_) | | | (_| |  __/" -ForegroundColor Magenta
Write-Host " \____|_|_| .__/|_|  \___/|_|  \__, |\___|" -ForegroundColor Magenta
Write-Host "          |_|                  |___/"       -ForegroundColor Magenta

if (-not (Has "winget")) {
    Write-Host "winget nao encontrado. Instale o 'App Installer' pela Microsoft Store e rode de novo." -ForegroundColor Red
    exit 1
}

Step "Verificando ferramentas"
$pkgs = @(
    @{ cmd = "uv";     id = "astral-sh.uv";      name = "uv (gerenciador Python)" },
    @{ cmd = "node";   id = "OpenJS.NodeJS.LTS"; name = "Node.js LTS" },
    # FFmpeg fixo na 9.0.2: a 9.1 trava no "tpad+apad com -t" usado ao trocar a voz de um video
    @{ cmd = "ffmpeg"; id = "Gyan.FFmpeg";       name = "FFmpeg 9.0.2 (build full, com AMD AMF)"; version = "9.0.2" }
)
foreach ($p in $pkgs) {
    if (Has $p.cmd) { Write-Host "  [ok] $($p.name)" -ForegroundColor Green; continue }
    Write-Host "  [..] instalando $($p.name)" -ForegroundColor Yellow
    $extra = @(); if ($p.version) { $extra = @("--version", $p.version) }
    winget install -e --id $p.id @extra --accept-source-agreements --accept-package-agreements --silent
    Refresh-Path
}
Refresh-Path
foreach ($p in $pkgs) {
    if (-not (Has $p.cmd)) {
        Write-Host "`n$($p.name) foi instalado mas ainda nao aparece no PATH." -ForegroundColor Red
        Write-Host "Feche esta janela, abra de novo e rode scripts\instalar.bat outra vez." -ForegroundColor Red
        exit 1
    }
}

Step "Backend: Python 3.11 + dependencias (uv sync)"
Push-Location "$Root\backend"
uv sync --python 3.11
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "uv sync falhou" }
uv run python -c "from app.core.luts import ensure_luts; ensure_luts(); print('LUTs prontas')"
Pop-Location

Step "Frontend: dependencias e build"
Push-Location "$Root\frontend"
npm install --no-fund --no-audit
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "npm install falhou" }
npm run build
if ($LASTEXITCODE -ne 0) { Pop-Location; throw "build do frontend falhou" }
Pop-Location

Step "Motor de motion graphics (Remotion): Chrome headless + bundle"
Push-Location "$Root\frontend"
node scripts/render-motion.mjs --prepare
if ($LASTEXITCODE -ne 0) { Write-Host "Aviso: motor de motion graphics nao ficou pronto; os templates com camadas vao tentar de novo no 1o render." -ForegroundColor Yellow }
Pop-Location

Step "Baixando os modelos de fala: Parakeet (~660 MB) e Whisper 'small' de reserva (~480 MB), so na primeira vez"
Push-Location "$Root\backend"
uv run python -c "from app.core.transcribe import prepare; prepare(); print('Modelos prontos')"
if ($LASTEXITCODE -ne 0) { Write-Host "Aviso: os modelos de fala baixam sozinhos na 1a transcricao." -ForegroundColor Yellow }
Pop-Location

Step "Baixando a voz local padrao (Piper Faber, ~60 MB)"
Push-Location "$Root\backend"
uv run python -c "from app.modules.voice.engines import piper_download; piper_download('pt_BR-faber-medium'); print('Voz pronta')"
if ($LASTEXITCODE -ne 0) { Write-Host "Aviso: a voz baixa sozinha no 1o uso da area Voz." -ForegroundColor Yellow }
Pop-Location
Write-Host "(Clonagem de voz e opcional: instale pela pagina Voz > Clonar voz.)" -ForegroundColor DarkGray

Write-Host "`nTudo pronto! Para abrir o ClipForge: scripts\iniciar.bat" -ForegroundColor Green
