# Monta o pacote do ClipForge para Windows e gera o instalador (.exe).
# Precisa de: uv, Node.js, git e Inno Setup 6. Uso, na raiz do repositorio:
#   powershell -ExecutionPolicy Bypass -File installer\build.ps1 [-OutDir pasta] [-SkipStage]
param(
    [string]$Version = "0.6.0",
    [string]$OutDir = "$PSScriptRoot\build\out",
    [switch]$SkipStage   # reaproveita o pacote ja montado e atualiza so o codigo do app de bandeja
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$Build = "$PSScriptRoot\build"
$Stage = "$Build\stage"
$Cache = "$Build\cache"

# FFmpeg oficial do Gyan (build shared: ffmpeg e ffprobe dividem as DLLs; tem h264_amf/nvenc/qsv)
# Nao subir para a 9.1: ela trava ao juntar tpad + apad com -t (trocar a voz de um video nunca termina).
# Ao mudar a versao, rode installer\testar-pacote.ps1 depois de instalar.
$FfmpegUrl = "https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-full_build-shared.zip"
$FfmpegSha = "8d31e162f1616e37aab3fa2db991b97e1b8dbeb1c8465fd81a81be16ff91b328"

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 nao encontrado (winget install JRSoftware.InnoSetup)" }
foreach ($c in "uv", "node", "npm.cmd", "git") { if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { throw "$c nao encontrado no PATH" } }

function Copy-Tracked([string[]]$Paths) {
    # so arquivos do repositorio: .env, dados, musicas e caches locais nunca entram no pacote
    $files = git -C $Root -c core.quotepath=off ls-files -co --exclude-standard -- $Paths
    if ($LASTEXITCODE -ne 0) { throw "git ls-files falhou" }
    foreach ($f in $files) {
        $src = Join-Path $Root $f
        if (-not (Test-Path -LiteralPath $src)) { continue }
        $dst = Join-Path $Stage $f
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($dst)) | Out-Null
        [IO.File]::Copy($src, $dst, $true)
    }
}

if (-not $SkipStage) {
    Step "Copiando o codigo"
    if (Test-Path $Stage) { cmd /c rmdir /s /q "$Stage" }
    New-Item -ItemType Directory -Force $Stage, $Cache, "$Stage\bin" | Out-Null
    Copy-Tracked @("backend/app", "backend/pyproject.toml", "backend/uv.lock", "frontend", "assets", "templates",
                   "engines", ".env.example")
    # o e-mail de administrador do dono do projeto nao vai para o PC de outras pessoas
    $envFile = "$Stage\.env.example"
    $txt = [IO.File]::ReadAllText($envFile) -replace '(?m)^(CLIPFORGE_ADMIN_EMAILS=)[^\r\n]*', '$1'
    [IO.File]::WriteAllText($envFile, $txt, (New-Object Text.UTF8Encoding($false)))

    Step "Python, interface e FFmpeg (em paralelo)"
    $jobs = @()
    $jobs += Start-Job -Name python -ArgumentList $Stage, $Cache -ScriptBlock {
        param($Stage, $Cache)
        function Run { & $args[0] $args[1..($args.Count - 1)]; if ($LASTEXITCODE -ne 0) { throw "falhou: $args" } }
        Run uv python install 3.11 --install-dir "$Cache\python" --no-bin --no-registry
        $py = Get-ChildItem "$Cache\python" -Directory -Filter "cpython-3.11.*" |
            Where-Object { -not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) } |
            Sort-Object { [version]($_.Name -replace '^cpython-([\d.]+)-.*', '$1') } | Select-Object -Last 1
        Copy-Item $py.FullName "$Stage\python" -Recurse
        Push-Location "$Stage\backend"
        Run uv export --frozen --no-dev --no-hashes -o "$Cache\requirements.txt" -q
        Pop-Location
        # msvc-runtime: DLLs do Visual C++ ao lado do python.exe (PC limpo nao tem; onnxruntime/ctranslate2 precisam)
        Run uv pip install --python "$Stage\python\python.exe" --break-system-packages --link-mode copy `
            -r "$Cache\requirements.txt" "pystray==0.19.5" msvc-runtime
        foreach ($d in "include", "libs", "tcl", "Lib\test", "Lib\idlelib", "Lib\tkinter", "Lib\ensurepip") {
            if (Test-Path "$Stage\python\$d") { Remove-Item "$Stage\python\$d" -Recurse -Force }
        }
    }
    $jobs += Start-Job -Name interface -ArgumentList $Stage -ScriptBlock {
        param($Stage)
        function Run { & $args[0] $args[1..($args.Count - 1)]; if ($LASTEXITCODE -ne 0) { throw "falhou: $args" } }
        Set-Location "$Stage\frontend"
        Run npm.cmd ci --no-fund --no-audit
        Run npm.cmd run build
        # em execucao, so o motor de motion graphics usa o Node
        Run npm.cmd prune --omit=dev --no-fund --no-audit
        Get-ChildItem src | Where-Object Name -ne "motion" | Remove-Item -Recurse -Force
        foreach ($d in "intro", "public\tutorial", "node_modules\.cache", "node_modules\.vite") { if (Test-Path $d) { Remove-Item $d -Recurse -Force } }
    }
    $jobs += Start-Job -Name ffmpeg -ArgumentList $Stage, $Cache, $FfmpegUrl, $FfmpegSha -ScriptBlock {
        param($Stage, $Cache, $Url, $Sha)
        $ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
        $zip = "$Cache\$(Split-Path $Url -Leaf)"
        if (-not (Test-Path $zip) -or (Get-FileHash $zip).Hash -ne $Sha) {
            [Net.ServicePointManager]::SecurityProtocol = "Tls12"
            Invoke-WebRequest $Url -OutFile $zip -UseBasicParsing
        }
        if ((Get-FileHash $zip).Hash -ne $Sha) { throw "FFmpeg: arquivo baixado nao confere com o SHA-256 esperado" }
        $tmp = "$Cache\ffmpeg"
        if (Test-Path $tmp) { Remove-Item $tmp -Recurse -Force }
        Expand-Archive $zip $tmp
        $dir = (Get-ChildItem $tmp -Directory)[0].FullName
        Copy-Item "$dir\bin\*" "$Stage\bin" -Exclude "ffplay.exe"
        Copy-Item "$dir\LICENSE*" "$Stage\bin\FFMPEG-LICENSE.txt"
    }
    Wait-Job $jobs | Out-Null
    $bad = @()
    foreach ($j in $jobs) {
        $out = Receive-Job $j -ErrorAction SilentlyContinue -ErrorVariable errs 2>&1 | Out-String
        Write-Host "--- $($j.Name): $($j.State) ($([int]($j.PSEndTime - $j.PSBeginTime).TotalSeconds)s)"
        if ($j.State -ne "Completed") { Write-Host $out; $bad += $j.Name }
    }
    Remove-Job $jobs -Force
    if ($bad) { throw "Etapas com erro: $($bad -join ', ')" }

    Copy-Item (Get-Command node).Source "$Stage\bin\node.exe"
    Copy-Item (Get-Command uv).Source "$Stage\bin\uv.exe"   # usado so ao instalar a clonagem de voz (opcional)
}

Step "App de bandeja"
if (Test-Path "$Stage\desktop") { Remove-Item "$Stage\desktop" -Recurse -Force }
Copy-Item "$PSScriptRoot\desktop" "$Stage\desktop" -Recurse
Get-ChildItem $Stage -Recurse -Directory -Filter __pycache__ -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -notlike "$Stage\python\*" } | Remove-Item -Recurse -Force

Step "Conferindo o pacote"
$need = "python\python.exe", "python\pythonw.exe", "bin\ffmpeg.exe", "bin\ffprobe.exe", "bin\node.exe", "bin\uv.exe",
        "backend\app\main.py", "frontend\dist\index.html", "frontend\src\motion\index.ts",
        "frontend\node_modules\@remotion\renderer\package.json", "desktop\clipforge.ico", ".env.example"
$missing = $need | Where-Object { -not (Test-Path "$Stage\$_") }
if ($missing) { throw "Faltam arquivos no pacote: $($missing -join ', ')" }
if (Get-ChildItem $Stage -Recurse -Force -File -Filter ".env" | Where-Object { $_.FullName -notlike "*\node_modules\*" }) { throw "Ha um .env dentro do pacote" }
if ((Get-Content "$Stage\.env.example") -match '^CLIPFORGE_(ADMIN_EMAILS|SECRET_KEY|\w+_SECRET)=\S') { throw "Ha dado privado no .env.example do pacote" }
& "$Stage\python\python.exe" -I -c "import cv2, av, faster_whisper, onnx_asr, onnxruntime, piper, yt_dlp, pystray, uvicorn, fastapi, edge_tts, cryptography; print('modulos ok')"
if ($LASTEXITCODE -ne 0) { throw "O Python do pacote nao carrega as dependencias" }

Step "Gerando o instalador"
New-Item -ItemType Directory -Force $OutDir | Out-Null
& $iscc /Qp "/DAppVersion=$Version" "/DStage=$Stage" "/O$OutDir" "$PSScriptRoot\clipforge.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falhou" }
$exe = Get-Item "$OutDir\ClipForge-Instalador-$Version.exe"
Write-Host ("`nPronto: {0} ({1:N0} MB)" -f $exe.FullName, ($exe.Length / 1MB)) -ForegroundColor Green
Write-Host "SHA-256: $((Get-FileHash $exe).Hash)"
