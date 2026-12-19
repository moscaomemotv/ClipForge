"""Wrapper do FFmpeg/ffprobe: probe, execucao com progresso e escolha de encoder."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path
from typing import Callable, Sequence

from ..config import FFMPEG, FFPROBE, VIDEO_ENCODER

ProgressFn = Callable[[float], None]

_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0  # CREATE_NO_WINDOW


class FFmpegError(RuntimeError):
    pass


def _popen(cmd: Sequence[str], **kw):
    return subprocess.Popen(list(map(str, cmd)), creationflags=_NO_WINDOW, **kw)


def run(cmd: Sequence[str], cwd: str | Path | None = None) -> str:
    """Executa um comando e devolve stdout+stderr; levanta FFmpegError se falhar."""
    p = subprocess.run(list(map(str, cmd)), cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=_NO_WINDOW)
    if p.returncode != 0:
        raise FFmpegError(_tail(p.stderr) or f"Falha ao executar {cmd[0]}")
    return p.stdout + p.stderr


def _tail(text: str, n: int = 12) -> str:
    lines = [ln for ln in text.strip().splitlines() if ln.strip()]
    return "\n".join(lines[-n:])


def probe(path: str | Path) -> dict:
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", creationflags=_NO_WINDOW,
    )
    if out.returncode != 0:
        raise FFmpegError(f"Nao foi possivel ler o video: {_tail(out.stderr)}")
    data = json.loads(out.stdout)
    v = next((s for s in data["streams"] if s.get("codec_type") == "video"), None)
    a = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    duration = float(data["format"].get("duration") or (v or {}).get("duration") or 0)
    info: dict = {"duration": duration, "has_audio": a is not None, "has_video": v is not None}
    if v:
        w, h = int(v["width"]), int(v["height"])
        rotation = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rotation = int(float(sd["rotation"]))
        if "rotate" in (v.get("tags") or {}):
            rotation = int(v["tags"]["rotate"])
        if abs(rotation) % 180 == 90:
            w, h = h, w
        num, _, den = (v.get("avg_frame_rate") or "30/1").partition("/")
        fps = float(num) / float(den or 1) if float(den or 1) else 30.0
        info.update(width=w, height=h, fps=round(fps, 3) or 30.0, rotation=rotation,
                    vcodec=v.get("codec_name"), aspect=round(w / h, 4) if h else 0)
    return info


def run_with_progress(cmd: Sequence[str], duration: float, on_progress: ProgressFn | None = None,
                      cwd: str | Path | None = None) -> None:
    """Executa ffmpeg lendo -progress para reportar 0..1."""
    full = [FFMPEG, "-hide_banner", "-nostdin", "-y", "-progress", "pipe:1", "-nostats", *cmd[1:]] \
        if cmd and cmd[0] == FFMPEG else list(cmd)
    proc = _popen(full, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                  encoding="utf-8", errors="replace")
    err_lines: list[str] = []

    import threading

    def _drain():
        assert proc.stderr
        for line in proc.stderr:
            err_lines.append(line)
            if len(err_lines) > 200:
                del err_lines[:100]

    t = threading.Thread(target=_drain, daemon=True)
    t.start()
    assert proc.stdout
    try:
        for line in proc.stdout:
            if on_progress and line.startswith("out_time_us=") and duration > 0:
                try:
                    us = int(line.split("=", 1)[1])
                    on_progress(min(0.999, us / 1e6 / duration))
                except ValueError:
                    pass
    except BaseException:
        proc.kill()
        raise
    proc.wait()
    t.join(timeout=2)
    if proc.returncode != 0:
        raise FFmpegError(_tail("".join(err_lines)) or "FFmpeg falhou")
    if on_progress:
        on_progress(1.0)


def ffmpeg_cmd(*args: str | Path) -> list[str]:
    return [FFMPEG, *map(str, args)]


@lru_cache(maxsize=1)
def ffmpeg_version() -> tuple[int, int]:
    out = run([FFMPEG, "-hide_banner", "-version"])
    m = re.search(r"version (?:n)?(\d+)\.(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else (6, 0)


def filter_script_args(script_path: str | Path) -> list[str]:
    """Le um filter_complex grande de arquivo (evita limite de linha de comando do Windows)."""
    if ffmpeg_version() >= (7, 1):
        return ["-/filter_complex", str(script_path)]
    return ["-filter_complex_script", str(script_path)]


@lru_cache(maxsize=1)
def video_encoder() -> str:
    if VIDEO_ENCODER != "auto":
        return VIDEO_ENCODER
    for enc in ("h264_amf", "h264_nvenc", "h264_qsv"):
        try:
            run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                 "color=black:s=256x256:d=0.2", "-c:v", enc, "-f", "null", "-"])
            return enc
        except FFmpegError:
            continue
        except FileNotFoundError:
            break
    return "libx264"


def encode_args(quality: str = "high") -> list[str]:
    """Argumentos de encode H.264 + AAC para a saida final."""
    enc = video_encoder()
    if enc == "h264_amf":
        v = ["-c:v", "h264_amf", "-quality", "quality", "-rc", "cqp",
             "-qp_i", "18" if quality == "high" else "23", "-qp_p", "20" if quality == "high" else "25"]
    elif enc == "h264_nvenc":
        v = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19" if quality == "high" else "24"]
    elif enc == "h264_qsv":
        v = ["-c:v", "h264_qsv", "-global_quality", "20" if quality == "high" else "25"]
    else:
        v = ["-c:v", "libx264", "-preset", "medium" if quality == "high" else "veryfast",
             "-crf", "18" if quality == "high" else "23"]
    return [*v, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-movflags", "+faststart"]


def intermediate_args() -> list[str]:
    """Encode rapido e quase sem perdas para arquivos temporarios entre etapas."""
    return ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p",
            "-c:a", "pcm_s16le"]


def extract_audio(src: str | Path, dst: str | Path, sr: int = 16000) -> Path:
    run([FFMPEG, "-hide_banner", "-nostdin", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar",
         str(sr), "-c:a", "pcm_s16le", str(dst)])
    return Path(dst)


def thumbnail(src: str | Path, dst: str | Path, at: float = 1.0, width: int = 480) -> Path | None:
    try:
        run([FFMPEG, "-hide_banner", "-nostdin", "-y", "-ss", f"{at:.2f}", "-i", str(src),
             "-frames:v", "1", "-vf", f"scale={width}:-2", str(dst)])
        return Path(dst)
    except FFmpegError:
        return None


def measure_loudnorm(src: str | Path, audio_filters: str, target_i: float = -14.0,
                     target_tp: float = -1.0, target_lra: float = 11.0) -> dict | None:
    """1o passe do loudnorm: mede o audio ja processado pela cadeia."""
    af = (audio_filters + "," if audio_filters else "") + \
        f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    out = run([FFMPEG, "-hide_banner", "-nostdin", "-i", str(src), "-vn", "-af", af, "-f", "null", "-"])
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", out, re.S)
    if not m:
        return None
    data = json.loads(m.group(0))
    try:
        if float(data["input_i"]) == float("-inf"):
            return None
    except (KeyError, ValueError):
        return None
    return data


def loudnorm_filter(measured: dict | None, target_i: float = -14.0, target_tp: float = -1.0,
                    target_lra: float = 11.0) -> str:
    if not measured:
        return f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
    return (f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}"
            f":measured_I={measured['input_i']}:measured_TP={measured['input_tp']}"
            f":measured_LRA={measured['input_lra']}:measured_thresh={measured['input_thresh']}"
            f":offset={measured['target_offset']}:linear=true")


def safe_name(name: str) -> str:
    name = re.sub(r"[^\w\-. ]+", "_", name, flags=re.UNICODE).strip(" .")
    return name[:80] or "video"


def which_ffmpeg() -> bool:
    try:
        run([FFMPEG, "-hide_banner", "-version"])
        run([FFPROBE, "-hide_banner", "-version"])
        return True
    except (FFmpegError, FileNotFoundError, OSError):
        return False


os.environ.setdefault("AV_LOG_FORCE_NOCOLOR", "1")


def filter_path(path: str | Path, cwd: str | Path) -> str:
    """Caminho seguro para usar DENTRO de um filtro (ass=, lut3d=, sendcmd=...).

    No Windows o ':' de 'C:' quebra a sintaxe de filtros, entao preferimos um
    caminho relativo ao diretorio de trabalho do ffmpeg; se estiver em outro
    disco, escapamos o ':'.
    """
    path, cwd = Path(path).resolve(), Path(cwd).resolve()
    try:
        rel = os.path.relpath(path, cwd)
        return Path(rel).as_posix()
    except ValueError:  # outro disco no Windows
        return path.as_posix().replace(":", r"\:")


def ass_filter(ass_file: str | Path, cwd: str | Path) -> str:
    from ..config import FONTS_DIR

    return f"ass='{filter_path(ass_file, cwd)}':fontsdir='{filter_path(FONTS_DIR, cwd)}'"
