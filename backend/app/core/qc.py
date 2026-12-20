"""Revisao Rapida (controle de qualidade) de um video pronto, antes de postar."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from .. import config
from . import ffmpeg


def _check(cid: str, label: str, ok: bool | None, detail: str) -> dict[str, Any]:
    # ok: True = passou, False = problema, None = aviso
    return {"id": cid, "label": label, "status": "ok" if ok else ("warn" if ok is None else "fail"), "detail": detail}


def _detect(src: Path, vf: str | None, af: str | None, pattern: str) -> list[tuple[float, float]]:
    args = [config.FFMPEG, "-hide_banner", "-nostdin", "-i", str(src)]
    args += ["-vf", vf, "-an"] if vf else ["-af", af, "-vn"]
    out = ffmpeg.run([*args, "-f", "null", "-"])
    return [(float(a), float(b)) for a, b in re.findall(pattern, out)]


def run_qc(video: Path, target_lufs: float = -14.0) -> dict[str, Any]:
    info = ffmpeg.probe(video)
    dur = float(info.get("duration") or 0)
    checks = []
    w, h = info.get("width"), info.get("height")
    horizontal = bool(w and h and w > h)
    checks.append(_check("res", "Resolução 1920x1080" if horizontal else "Resolução 1080x1920",
                         (w, h) == ((1920, 1080) if horizontal else (1080, 1920)), f"{w}x{h}"))
    fps = float(info.get("fps") or 0)
    checks.append(_check("fps", "FPS (24 a 60)", 23.9 <= fps <= 60.5, f"{fps:g} fps"))
    if horizontal:
        checks.append(_check("dur", "Duração para YouTube", dur >= 1, f"{dur:.1f} s"))
    else:
        checks.append(_check("dur", "Duração para Reels/TikTok/Shorts",
                             True if dur <= 90 else (None if dur <= 180 else False),
                             f"{dur:.1f} s" + ("" if dur <= 90 else " (Reels aceita até 90 s; Shorts até 3 min)")))
    blacks = _detect(video, "blackdetect=d=0.1:pix_th=0.10", None,
                     r"black_start:([\d.]+)\s+black_end:([\d.]+)")
    start_black = any(a <= 0.05 for a, _ in blacks)
    end_black = any(b >= dur - 0.1 for _, b in blacks)
    checks.append(_check("black", "Sem tela preta no início/fim", not (start_black or end_black),
                         "ok" if not (start_black or end_black) else
                         ("tela preta no início" if start_black else "") + (" e " if start_black and end_black else "")
                         + ("tela preta no fim" if end_black else "")))
    if info.get("has_audio"):
        m = ffmpeg.measure_loudnorm(video, "", target_lufs)
        if m:
            i, tp = float(m["input_i"]), float(m["input_tp"])
            checks.append(_check("lufs", f"Volume em {target_lufs:g} LUFS", abs(i - target_lufs) <= 1.0,
                                 f"{i:.1f} LUFS integrado"))
            checks.append(_check("peak", "Pico abaixo de -1 dBTP", tp <= -0.8, f"{tp:.1f} dBTP"))
        sil = _detect(video, None, "silencedetect=n=-40dB:d=0.8",
                      r"silence_start: (-?[\d.]+)[\s\S]*?silence_end: ([\d.]+)")
        first = next((b for a, b in sil if a <= 0.05), 0.0)
        checks.append(_check("hook", "Fala começa no 1º segundo (gancho)", True if first <= 1.0 else None,
                             "ok" if first <= 1.0 else f"{first:.1f} s de silêncio no início"))
    else:
        checks.append(_check("audio", "Tem áudio", False, "vídeo sem trilha de áudio"))
    size_mb = video.stat().st_size / 1e6
    checks.append(_check("size", "Tamanho do arquivo", True if size_mb < 250 else None, f"{size_mb:.1f} MB"))
    return {"checks": checks, "passed": all(c["status"] != "fail" for c in checks), "duration": dur}


def original_audio(src: Path, start: float, end: float, out: Path) -> Path:
    """Audio original (sem master) do mesmo trecho, para comparar A/B."""
    if not out.exists():
        ffmpeg.run([config.FFMPEG, "-hide_banner", "-nostdin", "-y", "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}",
                    "-i", str(src), "-vn", "-c:a", "aac", "-b:a", "160k", str(out)])
    return out
