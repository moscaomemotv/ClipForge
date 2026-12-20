"""Motions dos templates nos cortes: zoom (punch-in / pulso / push), flash, barra de progresso e gancho.

Tudo vira filtro do ffmpeg (ou evento ASS, no caso do gancho), na linha do tempo do corte (t=0 no inicio).
A mesma logica de tempo existe em frontend/src/lib/templates.ts para o preview bater com o render.
"""
from __future__ import annotations

import re
from typing import Any

from ...core import subtitles

EMPHASIS = re.compile(r"[!?]$")
MAX_ZOOM = 1.4


def zoom_events(words: list[dict[str, Any]], duration: float, zoom: dict[str, Any]) -> list[dict[str, float]]:
    """Momentos de zoom. Cada evento: s/e (segundos), z (zoom extra, 0.1 = +10%), ramp (s)."""
    mode, k, every = zoom.get("mode", "none"), float(zoom.get("intensity", 1.0)), float(zoom.get("interval", 3.0))
    if mode == "none" or k <= 0 or duration <= 0.5:
        return []
    if mode == "push":
        return [{"s": 0.0, "e": duration, "z": 0.10 * k, "ramp": -1.0}]   # ramp<0 = rampa linear do clipe todo
    starts: list[float] = []
    last = -99.0
    if mode == "punch":
        for w in words:          # primeiro as palavras de enfase (! ? ou marcadas)
            if (EMPHASIS.search(w["w"]) or w.get("emph")) and w["s"] - last >= every * 0.7 and w["s"] > 0.4:
                starts.append(w["s"])
                last = w["s"]
    taken = sorted(starts)
    for w in words:              # depois preenche os vazios para nunca ficar parado mais que "interval"
        s = w["s"]
        if s < 0.4:
            continue
        prev = max([x for x in taken if x <= s], default=-99.0)
        nxt = min([x for x in taken if x > s], default=99999.0)
        if s - prev >= every and nxt - s >= every * 0.5:
            taken.append(s)
            taken.sort()
    if mode == "punch":
        hold = min(1.6, every * 0.55)
        return [{"s": max(0.0, s - 0.05), "e": min(duration, s + hold), "z": 0.12 * k, "ramp": 0.12} for s in taken]
    # pulse: batida curta
    return [{"s": max(0.0, s - 0.02), "e": min(duration, s + 0.38), "z": 0.06 * k, "ramp": 0.1} for s in taken]


def zoom_filter(events: list[dict[str, float]], w: int, h: int, fps: float) -> str:
    if not events:
        return ""
    terms = []
    for p in events:
        if p["ramp"] < 0:
            terms.append(f"{p['z']:.4f}*min(1,it/{max(p['e'], 0.1):.3f})")
        else:
            r = p["ramp"]
            terms.append(f"{p['z']:.4f}*min(1,max(0,(it-{p['s']:.3f})/{r}))*min(1,max(0,({p['e']:.3f}-it)/{r}))")
    z = "1+" + "+".join(terms)
    # zoompan precisa de entrada maior para nao serrilhar; sobe 2x antes e volta no s=
    return (f"scale={w * 2}:{h * 2}:flags=bicubic,zoompan=z='min({MAX_ZOOM},{z})':d=1"
            f":x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={w}x{h}:fps={fps:g}")


def flash_filter(events: list[dict[str, float]], duration: float, transition: dict[str, Any],
                 interval: float) -> str:
    if transition.get("type") != "flash" or float(transition.get("intensity", 0)) <= 0:
        return ""
    starts = [e["s"] for e in events if e["ramp"] >= 0]
    if not starts:   # sem punch: pisca no ritmo do intervalo
        starts = [x * interval for x in range(1, int(duration / interval) + 1)]
    starts = [s for s in starts if 0.2 < s < duration - 0.1][:120]
    if not starts:
        return ""
    alpha = min(0.85, 0.6 * float(transition["intensity"]))
    enable = "+".join(f"between(t,{s:.3f},{s + 0.07:.3f})" for s in starts)
    return f"drawbox=x=0:y=0:w=iw:h=ih:color=white@{alpha:.2f}:t=fill:enable='{enable}'"


def progress_chain(src: str, dst: str, duration: float, bar: dict[str, Any], w: int, h: int, fps: float) -> list[str]:
    """Barra que enche da esquerda para a direita durante o corte (trilho escuro por baixo)."""
    if not bar.get("enabled"):
        return []
    bh = max(2, int(bar["height"]) // 2 * 2)
    y = "0" if bar.get("position") == "top" else f"{h - bh}"
    col = "0x" + bar["color"].lstrip("#")
    return [f"color=c={col}:s={w}x{bh}:r={fps:g}:d={duration + 1:.3f}[pbar]",
            f"[{src}]drawbox=x=0:y={y}:w=iw:h={bh}:color=black@0.35:t=fill[pbt]",
            f"[pbt][pbar]overlay=x='-w+w*t/{max(duration, 0.1):.3f}':y={y}:shortest=1[{dst}]"]


def wrap_lines(text: str, max_chars: int, max_lines: int = 3) -> list[str]:
    lines: list[str] = []
    cur = ""
    for word in text.split():
        if cur and len(cur) + 1 + len(word) > max_chars:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}".strip()
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,;:") + "…"
    return lines


def hook_ass(hook: dict[str, Any], text: str, width: int, height: int) -> tuple[list[str], list[str]]:
    """Estilo + evento ASS do gancho (titulo no topo nos primeiros segundos)."""
    if not hook.get("enabled") or not text.strip():
        return [], []
    scale = min(width, height) / 1080
    size = int(hook["size"] * scale)
    if hook.get("uppercase"):
        text = text.upper()
    max_chars = max(8, int(width * 0.84 / (size * 0.56)))
    lines = wrap_lines(text, max_chars)
    style = hook.get("style", "box")
    col, bg = subtitles.ass_color(hook["color"]), subtitles.ass_color(hook["bg"])
    if style == "box":
        border, out_col, back, outline, shadow = 3, bg, bg, round(16 * scale, 1), 0
    elif style == "glow":
        border, out_col, back, outline, shadow = 1, bg, subtitles.ass_color("#000000", 1), round(6 * scale, 1), 0
    else:
        border, out_col, back = 1, subtitles.ass_color("#000000"), subtitles.ass_color("#000000", 0.4)
        outline, shadow = round(5 * scale, 1), round(3 * scale, 1)
    mv = int(height * float(hook["position_v"]) / 100)
    style_line = (f"Style: Hook,{hook['font']},{size},{col},{col},{out_col},{back},-1,0,0,0,100,100,0,0,"
                  f"{border},{outline},{shadow},8,{int(width * 0.06)},{int(width * 0.06)},{mv},1")
    dur = float(hook["duration"])
    blur = f"\\blur{8 * scale:.1f}" if style == "glow" else ""
    body = r"\N".join(subtitles._esc(x) for x in lines)  # noqa: SLF001
    ev = (f"Dialogue: 2,{subtitles._ts_ass(0.05)},{subtitles._ts_ass(0.05 + dur)},Hook,,0,0,0,,"  # noqa: SLF001
          f"{{\\fad(80,220)\\fscx60\\fscy60\\t(0,140,\\fscx108\\fscy108)\\t(140,230,\\fscx100\\fscy100){blur}}}{body}")
    return [style_line], [ev]


def hook_text(hook: dict[str, Any], clip_title: str) -> str:
    t = (hook.get("text") or "auto").strip()
    return clip_title if t.lower() == "auto" else t
