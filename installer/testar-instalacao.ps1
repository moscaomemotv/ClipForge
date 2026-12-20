# Instala o ClipForge neste PC e confere: atalhos, motor, interface, preparo da 1a abertura, fechar e reabrir.
# No fim o app fica instalado e aberto. Resultado em installer\build\teste-instalacao.txt
#   powershell -ExecutionPolicy Bypass -File installer\testar-instalacao.ps1 -Exe caminho\ClipForge-Instalador-x.exe
param([string]$Exe)   # sem -Exe: testa o que ja esta instalado
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Out = "$PSScriptRoot\build\teste-instalacao.txt"
$App = "$env:LOCALAPPDATA\Programs\ClipForge"
$Data = "$env:LOCALAPPDATA\ClipForge"
$Lnk = Join-Path ([Environment]::GetFolderPath("Programs")) "ClipForge.lnk"
Set-Content $Out "inicio $(Get-Date -Format s)" -Encoding UTF8
function Say($m) { Write-Host $m; Add-Content $Out $m -Encoding UTF8 }
function Wait-Until([scriptblock]$Test, [int]$Seconds) {
    $end = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $end) { $r = & $Test; if ($r) { return $r }; Start-Sleep -Milliseconds 300 }
    return $null
}
function Get-AppProcess { Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like "$App\*" } }
function Read-Json($p) { try { Get-Content $p -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json } catch { $null } }
function Open-App {
    Start-Process $Lnk
    $rt = Wait-Until { Read-Json "$Data\runtime.json" } 120
    if (-not $rt) { throw "o motor nao abriu; veja $Data\logs" }
    $h = Invoke-RestMethod "http://127.0.0.1:$($rt.port)/api/health" -TimeoutSec 30
    if ($h.data_dir -ne "$Data\data") { throw "respondeu outro motor: $($h.data_dir)" }
    Say "motor: porta $($rt.port) ffmpeg=$($h.ffmpeg) encoder=$($h.encoder) animados=$($h.motion_engine)"
    if (-not $h.ok -or -not $h.motion_engine) { throw "motor incompleto" }
    return $rt.port
}
try {
    if ($Exe) {
    $t = Get-Date
    $p = Start-Process $Exe -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/TASKS=desktopicon", "/LOG=`"$PSScriptRoot\build\setup.log`"" -PassThru -Wait
    Say "instalador: codigo $($p.ExitCode) em $([int]((Get-Date) - $t).TotalSeconds)s"
    if ($p.ExitCode -ne 0) { throw "instalacao falhou" }
    }
    foreach ($f in $Lnk, (Join-Path ([Environment]::GetFolderPath("Desktop")) "ClipForge.lnk")) {
        if (-not (Test-Path $f)) { throw "falta o atalho $f" }
    }
    Say "atalhos: ok"

    $port = Open-App
    $page = Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing
    $js = [regex]::Match($page.Content, '/assets/[^"]+\.js').Value
    Say "interface: $($page.StatusCode), js $((Invoke-WebRequest "http://127.0.0.1:$port$js" -UseBasicParsing).StatusCode)"
    $visible = Get-AppProcess | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue } | Where-Object { $_.MainWindowHandle -ne 0 }
    Say "janelas pretas visiveis: $(@($visible).Count)"

    $done = Wait-Until {
        $s = Read-Json "$Data\app.json"
        if ($s.prepared) { return "ok" }
        if (-not (Get-AppProcess | Where-Object Name -eq "pythonw.exe")) { return "fechou" }
    } 1500
    Say "preparo da 1a abertura: $done"
    if ($done -ne "ok") { throw "preparo nao terminou; veja $Data\logs\preparo.log" }

    $q = Start-Process "$App\python\pythonw.exe" -ArgumentList "`"$App\desktop\clipforge_desktop.py`" --sair" -PassThru -Wait
    $left = @(Wait-Until { if (-not (Get-AppProcess)) { "limpo" } } 10)
    Say "fechar: codigo $($q.ExitCode), processos restantes: $(@(Get-AppProcess).Count)"
    if ($q.ExitCode -ne 0 -or -not $left) { throw "nao fechou por completo" }
    Open-App | Out-Null
    Say "RESULTADO: PASSOU"
} catch {
    Say "RESULTADO: FALHOU - $_"
    exit 1
}
