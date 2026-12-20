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


def _merge(events: list[dict[str, float]], gap: float) -> list[dict[str, float]]:
    """Junta zooms muito proximos: fica no zoom em vez de sair e entrar de novo (efeito "soluço")."""
    out: list[dict[str, float]] = []
    for ev in sorted(events, key=lambda x: x["s"]):
        if out and ev["s"] - out[-1]["e"] < gap:
            out[-1]["e"] = max(out[-1]["e"], ev["e"])
            out[-1]["z"] = max(out[-1]["z"], ev["z"])
        else:
            out.append(dict(ev))
    return out


def zoom_events(words: list[dict[str, Any]], duration: float, zoom: dict[str, Any]) -> list[dict[str, float]]:
    """Momentos de zoom. Cada evento: s/e (segundos), z (zoom extra, 0.1 = +10%), rin/rout (rampas em s).

    ramp < 0 marca os modos continuos: -1 = push (aproximacao lenta), -2 = drift (respira devagar).
    Todas as rampas usam easing (smoothstep), entao nada "pula" de um frame para o outro.
    """
    mode, k, every = zoom.get("mode", "none"), float(zoom.get("intensity", 1.0)), float(zoom.get("interval", 3.0))
    if mode == "none" or k <= 0 or duration <= 0.5:
        return []
    if mode == "push":
        return [{"s": 0.0, "e": duration, "z": 0.10 * k, "ramp": -1.0, "rin": 0.0, "rout": 0.0}]
    if mode == "drift":
        return [{"s": 0.0, "e": duration, "z": 0.07 * k, "ramp": -2.0, "rin": max(2.0, every * 2), "rout": 0.0}]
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
        hold = min(1.8, every * 0.6)
        evs = [{"s": max(0.0, s - 0.12), "e": min(duration, s + hold), "z": 0.10 * k, "ramp": 0.25,
                "rin": 0.25, "rout": 0.45} for s in taken]
        return _merge(evs, 0.7)
    # pulse: batida curta, mas com subida e descida suaves
    evs = [{"s": max(0.0, s - 0.06), "e": min(duration, s + 0.5), "z": 0.05 * k, "ramp": 0.14,
            "rin": 0.14, "rout": 0.3} for s in taken]
    return _merge(evs, 0.25)


def _smooth(u: str) -> str:
    """smoothstep(u) em expressao do ffmpeg, com u ja limitado a 0..1."""
    return f"(({u})*({u})*(3-2*({u})))"


def zoom_term(p: dict[str, float]) -> str:
    if p["ramp"] == -1:
        up = _smooth(f"clip(it/{max(p['e'], 0.1):.3f},0,1)")
        return f"{p['z']:.4f}*{up}"
    if p["ramp"] == -2:   # respira: entra e sai devagar, periodo = rin
        return f"{p['z']:.4f}*(1-cos(2*PI*it/{p['rin']:.3f}))/2"
    rin, rout = p.get("rin", p["ramp"]), p.get("rout", p["ramp"])
    up = _smooth(f"clip((it-{p['s']:.3f})/{rin:.3f},0,1)")
    down = _smooth(f"clip(({p['e']:.3f}-it)/{rout:.3f},0,1)")
    return f"{p['z']:.4f}*{up}*{down}"


def zoom_filter(events: list[dict[str, float]], w: int, h: int, fps: float) -> str:
    if not events:
        return ""
    z = "1+" + "+".join(zoom_term(p) for p in events)
    # zoompan precisa de entrada maior para nao serrilhar/tremer; sobe 2x antes e volta no s=
    return (f"scale={w * 2}:{h * 2}:flags=bicubic,zoompan=z='min({MAX_ZOOM},{z})':d=1"
            f":x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={w}x{h}:fps={fps:g}")


def flash_starts(events: list[dict[str, float]], duration: float, interval: float) -> list[float]:
    starts = [e["s"] + e.get("rin", 0) * 0.5 for e in events if e["ramp"] >= 0]
    if not starts:   # sem punch: no ritmo do intervalo
        starts = [x * interval for x in range(1, int(duration / interval) + 1)]
    return [s for s in starts if 0.2 < s < duration - 0.2][:60]


def flash_filter(events: list[dict[str, float]], duration: float, transition: dict[str, Any],
                 interval: float) -> str:
    """Brilho rapido que sobe e se apaga suave (antes era um quadro branco duro, que parecia corte)."""
    kind, k = transition.get("type"), float(transition.get("intensity", 0))
    if kind not in ("flash", "glow") or k <= 0:
        return ""
    starts = flash_starts(events, duration, interval)
    if not starts:
        return ""
    if kind == "flash":
        amp, decay = min(0.45, 0.32 * k), 0.12
    else:   # glow: mais fraco e mais longo, para vlog/lifestyle
        amp, decay = min(0.25, 0.16 * k), 0.3
    terms = "+".join(f"if(gte(t,{s:.3f}),min(1,(t-{s:.3f})/0.05)*exp(-(t-{s:.3f})/{decay}),0)" for s in starts)
    return f"eq=brightness='{amp:.3f}*({terms})':eval=frame"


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
