"""Cadeia de mixagem e masterizacao de voz feita so com filtros do FFmpeg.

highpass -> reducao de ruido -> EQ vocal -> compressor -> de-esser -> loudnorm (-14 LUFS, 2 passes)
"""
from __future__ import annotations

from typing import Any

DEFAULT_AUDIO: dict[str, Any] = {
    "enabled": True,
    "highpass": True,
    "denoise": "light",      # off | light | strong
    "eq": True,
    "compressor": True,
    "deesser": True,
    "loudness": -14.0,       # LUFS integrado (padrao YouTube/Spotify/Reels)
    "true_peak": -1.0,
    "extra": "",             # filtros extras (tratamentos de voz da area YouTube)
}


def resolve(opts: dict[str, Any] | None) -> dict[str, Any]:
    return {**DEFAULT_AUDIO, **{k: v for k, v in (opts or {}).items() if v is not None}}


def chain(opts: dict[str, Any] | None) -> str:
    """Filtros de audio antes da normalizacao (o loudnorm e aplicado a parte, em 2 passes)."""
    o = resolve(opts)
    if not o["enabled"]:
        return ""
    f: list[str] = []
    if o["highpass"]:
        f.append("highpass=f=80:poles=2")
    if o["denoise"] == "light":
        f.append("afftdn=nr=10:nf=-40:tn=1")
    elif o["denoise"] == "strong":
        f.append("afftdn=nr=20:nf=-30:tn=1")
    if o["eq"]:
        f += [
            "equalizer=f=250:t=q:w=1.0:g=-3",     # tira o "embolado"
            "equalizer=f=3500:t=q:w=1.2:g=2.5",   # presenca/inteligibilidade
            "equalizer=f=11000:t=q:w=0.8:g=1.5",  # ar
        ]
    if o["compressor"]:
        f.append("acompressor=threshold=0.089:ratio=3:attack=8:release=120:makeup=1.6:knee=3")
    if o["deesser"]:
        f.append("deesser=i=0.35:m=0.5:f=0.5:s=o")
    if o.get("extra"):
        f.append(str(o["extra"]))
    return ",".join(f)
