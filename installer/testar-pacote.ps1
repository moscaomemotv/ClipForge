# Roda os testes do projeto e uma transcricao real com o ClipForge INSTALADO, sem usar o Python, o Node
# nem o FFmpeg deste PC. Dados em pasta temporaria. Resultado em installer\build\teste-pacote.txt
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Out = "$PSScriptRoot\build\teste-pacote.txt"
$App = "$env:LOCALAPPDATA\Programs\ClipForge"
$Tmp = "$PSScriptRoot\build\teste-pacote"
Set-Content $Out "inicio $(Get-Date -Format s)" -Encoding UTF8
function Say($m) { Write-Host $m; Add-Content $Out $m -Encoding UTF8 }
try {
    if (Test-Path $Tmp) { Remove-Item $Tmp -Recurse -Force }
    New-Item -ItemType Directory "$Tmp\tests", "$Tmp\data" | Out-Null
    Copy-Item "$Root\backend\tests\*.py" "$Tmp\tests"
    cmd /c "`"$App\bin\uv.exe`" pip install --python `"$App\python\python.exe`" --target `"$Tmp\pytest`" pytest -q 2>&1"
    if ($LASTEXITCODE -ne 0) { throw "nao consegui baixar o pytest" }
    $env:Path = "$App\bin;$env:SystemRoot\System32;$env:SystemRoot"
    $env:PYTHONPATH = "$Tmp\pytest"; $env:PYTHONDONTWRITEBYTECODE = "1"; $env:PYTHONNOUSERSITE = "1"; $env:PYTHONIOENCODING = "utf-8"
    $env:CLIPFORGE_DATA_DIR = "$Tmp\data"; $env:CLIPFORGE_MODELS_DIR = "$env:LOCALAPPDATA\ClipForge\models"
    $env:CLIPFORGE_ENV_FILE = "$Tmp\sem-env"; $env:CLIPFORGE_MOTION_CACHE = "$env:LOCALAPPDATA\ClipForge\cache\motion"
    $env:CLIPFORGE_FFMPEG = "$App\bin\ffmpeg.exe"; $env:CLIPFORGE_FFPROBE = "$App\bin\ffprobe.exe"
    $env:CLIPFORGE_NODE = "$App\bin\node.exe"; $env:CLIPFORGE_TEST_MOTION = "1"
    Set-Location "$App\backend"
    cmd /c "`"$App\python\python.exe`" -m pytest -q -rs -p no:cacheprovider --rootdir `"$Tmp`" `"$Tmp\tests`" > `"$Tmp\pytest.txt`" 2>&1"
    $tests = $LASTEXITCODE
    Say "testes: codigo $tests - $(Get-Content "$Tmp\pytest.txt" -Tail 1)"
    $py = @"
import sys
from app.core.transcribe import transcribe
r = transcribe(sys.argv[1])
t = " ".join(s["text"].strip() for s in r["segments"])
print(r["language"], len(t.split()), "palavras:", t[:160])
"@
    [IO.File]::WriteAllText("$Tmp\fala.py", $py)
    $env:PYTHONPATH = "$App\backend"
    cmd /c "`"$App\python\python.exe`" `"$Tmp\fala.py`" `"$Root\frontend\public\tutorial\clipforge-tutorial.mp4`" > `"$Tmp\fala.txt`" 2>&1"
    $speech = $LASTEXITCODE
    Say "transcricao: codigo $speech - $(Get-Content "$Tmp\fala.txt" -Tail 1 -Encoding UTF8)"
    if ($tests -or $speech) { throw "veja $Tmp" }
    Say "RESULTADO: PASSOU"
} catch {
    Say "RESULTADO: FALHOU - $_"
    exit 1
}
