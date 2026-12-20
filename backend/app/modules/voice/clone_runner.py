"""Motor de clonagem (opcional): Chatterbox Multilingual rodando num ambiente Python separado.

Por que separado: ele traz o PyTorch e versoes fixas de varias bibliotecas. Instalado a parte
(engines/clone/.venv), o ClipForge continua leve para quem nao usa clonagem e nada quebra no app.

Na 1a vez: "Instalar motor de clonagem" (uv sync, ~1,5 GB) e o 1o uso baixa o modelo (~3 GB)
para models/hf. Depois funciona offline. Roda na CPU (GPU AMD nao tem CUDA): ~1 a 3 s de
processamento por segundo de fala, dependendo do processador.

O processo fica aberto entre um pedido e outro (carregar o modelo leva ~20 s) e fecha sozinho
depois de 10 min parado para devolver a memoria (~4 GB).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any, Callable

from ... import config
from .engines import VoiceError, uv_path

log = logging.getLogger("clipforge.voice.clone")
ENGINE_DIR = config.ROOT_DIR / "engines" / "clone"
HF_HOME = config.MODELS_DIR / "hf"
IDLE_SECONDS = int(os.getenv("CLIPFORGE_CLONE_IDLE", "600"))
_lock = threading.RLock()
_proc: subprocess.Popen | None = None
_last_use = 0.0
_loaded = False


def python_path() -> Path:
    venv = ENGINE_DIR / ".venv"
    return venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def model_downloaded() -> bool:
    snap = HF_HOME / "hub" / "models--ResembleAI--chatterbox" / "snapshots"
    return snap.is_dir() and any(p.name == "t3_mtl23ls_v2.safetensors" for p in snap.rglob("*.safetensors"))


def status() -> dict[str, Any]:
    installed = python_path().is_file()
    return {"installed": installed, "model_downloaded": model_downloaded(), "running": _proc is not None and _proc.poll() is None,
            "loaded": _loaded, "engine": "Chatterbox Multilingual (Resemble AI, MIT)", "device": "cpu"}


def _env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(HF_HOME=str(HF_HOME), HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_XET="1", PYTHONIOENCODING="utf-8",
               PYTHONUNBUFFERED="1", TOKENIZERS_PARALLELISM="false")
    env.pop("VIRTUAL_ENV", None)
    return env


def install(progress: Callable[[float, str | None], None]) -> dict[str, Any]:
    """Cria engines/clone/.venv com uv e baixa o modelo. Pode ser repetido (conserta instalacao quebrada)."""
    uv = uv_path()
    if not uv:
        raise VoiceError("Não encontrei o uv (instalado pelo scripts\\instalar.bat). Rode o instalador de novo.")
    progress(0.02, "Instalando o motor de clonagem (PyTorch CPU + Chatterbox, ~1,5 GB, só na 1ª vez)...")
    cmd = [uv, "sync", "--project", str(ENGINE_DIR), "--python", "3.11"]
    p = subprocess.Popen(cmd, cwd=ENGINE_DIR, env=_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, encoding="utf-8", errors="replace",
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    tail: list[str] = []
    n = 0
    for line in p.stdout:  # type: ignore[union-attr]
        line = line.strip()
        if not line:
            continue
        tail = (tail + [line])[-15:]
        n += 1
        progress(min(0.6, 0.02 + n * 0.004), f"Instalando: {line[:90]}")
    if p.wait() != 0:
        raise VoiceError("A instalação do motor de clonagem falhou:\n" + "\n".join(tail))
    progress(0.62, "Baixando o modelo de voz (~3 GB, só na 1ª vez)...")
    stop()
    request({"op": "load"}, lambda v, m: progress(0.62 + 0.37 * v, m), timeout=3 * 3600)
    return status()


def _start() -> subprocess.Popen:
    global _proc, _loaded
    py = python_path()
    if not py.is_file():
        raise VoiceError("O motor de clonagem ainda não está instalado. Na página Voz, clique em "
                         "\"Instalar motor de clonagem\".")
    worker = ENGINE_DIR / "clone_worker.py"
    log.info("iniciando motor de clonagem: %s", py)
    _proc = subprocess.Popen([str(py), "-u", str(worker)], cwd=ENGINE_DIR, env=_env(), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=sys.stderr if sys.stderr else subprocess.DEVNULL,
                             text=True, encoding="utf-8", errors="replace", bufsize=1,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _loaded = False
    first = _read(_proc, None, 120)
    if not first.get("ok"):
        stop()
        raise VoiceError(f"O motor de clonagem não abriu: {first.get('error')}")
    threading.Thread(target=_idle_watch, daemon=True).start()
    return _proc


def _read(p: subprocess.Popen, on_progress, timeout: float) -> dict[str, Any]:
    deadline = time.time() + timeout
    while True:
        if time.time() > deadline:
            stop()
            raise VoiceError("O motor de clonagem demorou demais e foi reiniciado.")
        line = p.stdout.readline()  # type: ignore[union-attr]
        if not line:
            code = p.poll()
            stop()
            raise VoiceError(f"O motor de clonagem fechou sozinho (código {code}). Veja a janela do ClipForge "
                             "para detalhes; se faltar memória, feche outros programas.")
        if not line.startswith("@@"):
            continue
        msg = json.loads(line[2:])
        if "progress" in msg and "ok" not in msg:
            if on_progress:
                on_progress(float(msg["progress"]), msg.get("message"))
            continue
        return msg


def request(cmd: dict[str, Any], on_progress=None, timeout: float = 3600) -> dict[str, Any]:
    global _last_use, _loaded
    with _lock:
        p = _proc if _proc is not None and _proc.poll() is None else _start()
        p.stdin.write(json.dumps(cmd, ensure_ascii=False) + "\n")  # type: ignore[union-attr]
        p.stdin.flush()  # type: ignore[union-attr]
        res = _read(p, on_progress, timeout)
        _last_use = time.time()
        if not res.get("ok"):
            raise VoiceError(f"Clonagem falhou: {res.get('error')}")
        _loaded = True
        return res


def stop() -> None:
    global _proc, _loaded
    with _lock:
        if _proc is not None:
            try:
                if _proc.poll() is None:
                    _proc.stdin.write('{"op":"quit"}\n')  # type: ignore[union-attr]
                    _proc.stdin.flush()  # type: ignore[union-attr]
                    _proc.wait(5)
            except Exception:  # noqa: BLE001
                _proc.kill()
            _proc = None
            _loaded = False


def _idle_watch() -> None:
    me = _proc
    while True:
        time.sleep(30)
        if _proc is not me or me is None or me.poll() is not None:
            return
        if time.time() - _last_use > IDLE_SECONDS and _lock.acquire(blocking=False):
            try:
                log.info("motor de clonagem parado ha %ss: liberando memoria", IDLE_SECONDS)
                stop()
            finally:
                _lock.release()
            return


def synth(sample: Path, conds_cache: Path, chunks: list[str], out_wav: Path, exaggeration: float = 0.5,
          cfg_weight: float = 0.5, on_progress=None) -> Path:
    request({"op": "tts", "sample": str(sample), "conds": str(conds_cache), "chunks": chunks, "out": str(out_wav),
             "lang": "pt", "exaggeration": exaggeration, "cfg_weight": cfg_weight}, on_progress)
    if not out_wav.is_file():
        raise VoiceError("O motor de clonagem não gerou o áudio")
    return out_wav
