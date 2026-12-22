"""Zooms dinamicos (punch-in nos jump cuts e nos momentos de enfase) e efeitos sutis."""
from __future__ import annotations

import re
from typing import Any

EMPHASIS = re.compile(r"[!?]$")


def zoom_plan(segments_out: list[tuple[float, float]], words: list[dict[str, Any]], duration: float,
              intensity: float = 1.0, jumpcut: bool = True, punch: bool = True) -> list[dict[str, float]]:
    """Lista de zooms na linha do tempo JA cortada.

    - jumpcut: alterna 1.0x / 1.08x a cada corte (esconde o "pulo" do jump cut)
    - punch:   zoom rapido de 1.15x em frases de enfase (no maximo 1 a cada ~8 s)
    """
    plan: list[dict[str, float]] = []
    if jumpcut:
        for i, (a, b) in enumerate(segments_out):
            if i % 2 == 1 and b - a > 0.6:
                plan.append({"s": a, "e": b, "z": 0.08 * intensity, "ramp": 0.0})
    if punch and words:
        last = -99.0
        for w in words:
            strong = EMPHASIS.search(w["w"]) or w.get("emph")
            if strong and w["s"] - last > 8 and w["s"] > 1.0:
                s = max(0.0, w["s"] - 0.6)
                e = min(duration, w["e"] + 0.9)
                plan.append({"s": s, "e": e, "z": 0.12 * intensity, "ramp": 0.18})
                last = w["s"]
    return plan


def zoom_expr(plan: list[dict[str, float]]) -> str:
    terms = []
    for p in plan:
        if p["ramp"] > 0:
            r = p["ramp"]
            terms.append(f"{p['z']:.3f}*min(1,max(0,(it-{p['s']:.3f})/{r}))*min(1,max(0,({p['e']:.3f}-it)/{r}))")
        else:
            terms.append(f"{p['z']:.3f}*between(it,{p['s']:.3f},{p['e']:.3f})")
    return "1" + "".join("+" + t for t in terms) if terms else "1"


def shake_expr(shakes: list[dict[str, float]], axis: str) -> str:
    """Tremida curta (problema/urgencia): deslocamento senoidal que some ao longo da janela."""
    f1, f2 = (23.0, 31.0) if axis == "x" else (29.0, 19.0)
    dim = "iw" if axis == "x" else "ih"
    return "".join(
        f"+{dim}*{s['a']:.4f}*sin({f1}*it+{f2 / 10:.2f})*max(0,1-(it-{s['s']:.3f})/{max(0.05, s['e'] - s['s']):.3f})"
        f"*between(it,{s['s']:.3f},{s['e']:.3f})" for s in shakes)


def zoompan_filter(plan: list[dict[str, float]], w: int, h: int, fps: float,
                   shakes: list[dict[str, float]] | None = None) -> str:
    if not plan:
        return ""
    z = zoom_expr(plan)
    x, y = "iw/2-iw/zoom/2", "ih/2-ih/zoom/2"
    if shakes:
        x = f"max(0,min(iw-iw/zoom,{x}{shake_expr(shakes, 'x')}))"
        y = f"max(0,min(ih-ih/zoom,{y}{shake_expr(shakes, 'y')}))"
    return (f"zoompan=z='min(1.5,{z})':d=1:x='{x}':y='{y}'"
            f":s={w}x{h}:fps={fps:g}")


def finishing_filters(vignette: bool = True, sharpen: bool = True) -> list[str]:
    f = []
    if sharpen:
        f.append("unsharp=5:5:0.45:5:5:0.0")
    if vignette:
        f.append("vignette=angle=PI/8:mode=forward")
    return f
