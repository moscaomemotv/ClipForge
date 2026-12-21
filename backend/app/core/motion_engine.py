"""Ponte com o motor de motion graphics (Remotion, em frontend/src/motion).

O Remotion renderiza so a camada grafica (PNG transparente por frame); o FFmpeg continua compondo
video + camada + legenda + audio e codificando (h264_amf na AMD). Assim o preview da interface
(@remotion/player) e o render usam exatamente os mesmos componentes React.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

from .. import config

FRONTEND = config.ROOT_DIR / "frontend"
SCRIPT = FRONTEND / "scripts" / "render-motion.mjs"


class MotionUnavailable(RuntimeError):
    pass


def node_bin() -> str | None:
    return os.getenv("CLIPFORGE_NODE") or shutil.which("node")


def available() -> bool:
    return bool(node_bin()) and SCRIPT.exists() and (FRONTEND / "node_modules" / "@remotion" / "renderer").exists()


_IMG_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


def _inline(url: str) -> str | None:
    """Imagem local vira data: URL: o Chrome do render nao tem o login, entao nao conseguiria abrir /files."""
    import base64

    path = config.DATA_DIR / url.removeprefix("/files/").split("?")[0]
    mime = _IMG_MIME.get(path.suffix.lower())
    try:
        if mime and path.is_file() and path.stat().st_size < 15_000_000 and config.DATA_DIR.resolve() in path.resolve().parents:
            return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode()
    except OSError:
        return None
    return None


def absolute_urls(obj: Any) -> Any:
    """/files/... -> data: (imagens locais) ou http://127.0.0.1:PORTA/files/... (o Chrome precisa de URL completa)."""
    base = f"http://127.0.0.1:{config.PORT}"
    if isinstance(obj, str) and obj.startswith("/files/"):
        return _inline(obj) or base + obj
    if isinstance(obj, list):
        return [absolute_urls(x) for x in obj]
    if isinstance(obj, dict):
        return {k: absolute_urls(v) for k, v in obj.items()}
    return obj


def render_overlay(props: dict[str, Any], out_dir: Path,
                   on_progress: Callable[[float], None] | None = None) -> tuple[Path, float]:
    """Renderiza a camada e devolve (padrao de arquivos para o ffmpeg, fps)."""
    if not available():
        raise MotionUnavailable("Motor de motion graphics nao instalado (rode scripts\\instalar.bat de novo).")
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    props_file = out_dir.parent / f"{out_dir.name}.props.json"
    props_file.write_text(json.dumps(absolute_urls(props), ensure_ascii=False), encoding="utf-8")
    cmd = [node_bin(), str(SCRIPT), str(props_file), str(out_dir)]
    kw: dict[str, Any] = {}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, cwd=FRONTEND, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", **kw)
    tail: list[str] = []
    assert proc.stdout
    for line in proc.stdout:
        if line.startswith("PROGRESS ") and on_progress:
            try:
                on_progress(float(line.split()[1]))
            except ValueError:
                pass
        else:
            tail = (tail + [line.rstrip()])[-25:]
    if proc.wait() != 0 or not (out_dir / "done.json").exists():
        raise RuntimeError("Falha no motor de motion graphics:\n" + "\n".join(tail))
    done = json.loads((out_dir / "done.json").read_text(encoding="utf-8"))
    return out_dir / done["pattern"], float(done["fps"])
