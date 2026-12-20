"""Template como Design System (tema visual).

O card escolhido na galeria define SO a identidade visual: paleta, fontes (sans + serifada + display),
fundo dos cards (grid escuro, grid claro, neon, clean, vidro), estilo de legenda e pacote de SFX.
Quem decide O QUE aparece e QUANDO e o Diretor de Edicao (core/scene_planner.py).

Um template pode trazer um bloco "theme" no JSON para sobrescrever qualquer campo derivado:

    "theme": {"palette": {"accent": "#8B5CF6"}, "fonts": {"serif": "Instrument Serif"},
              "background": "grid-dark", "sfx_pack": "neon"}
"""
from __future__ import annotations

import re
from typing import Any

BACKGROUNDS = ("grid-dark", "grid-light", "neon", "clean", "glass")
SERIF_FONTS = ("Instrument Serif",)

# som de cada momento do Diretor, por pacote (nomes de assets/sfx; core/sfx.py sintetiza todos)
SFX_PACKS: dict[str, dict[str, Any]] = {
    "padrao": {"hook": "whoosh", "item": "pop", "compare": "swipe", "compare_win": "ding", "strike": "pen",
               "keyword": "pop", "number": "ding", "money": "cash", "image": "swipe", "volume": 1.0},
    "suave": {"hook": "swipe", "item": "click", "compare": "swipe", "compare_win": "sparkle", "strike": "pen",
              "keyword": "sparkle", "number": "sparkle", "money": "sparkle", "image": "swipe", "volume": 0.7},
    "impacto": {"hook": "boom", "item": "pop", "compare": "whoosh", "compare_win": "riser", "strike": "pen",
                "keyword": "pop", "number": "ding", "money": "cash", "image": "whoosh", "volume": 1.1},
    "neon": {"hook": "riser", "item": "click", "compare": "glitch", "compare_win": "ding", "strike": "pen",
             "keyword": "glitch", "number": "ding", "money": "cash", "image": "swipe", "volume": 0.9},
    "gamer": {"hook": "bass_drop", "item": "pop", "compare": "glitch", "compare_win": "boom", "strike": "pen",
              "keyword": "glitch", "number": "pop", "money": "cash", "image": "whoosh", "volume": 1.0},
}

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _hex(v: Any, default: str) -> str:
    return v.upper() if isinstance(v, str) and _HEX.match(v) else default


def _lum(c: str) -> float:
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _background(t: dict[str, Any]) -> str:
    types = {layer.get("type") for layer in t.get("layers") or []}
    tags = " ".join(str(x).lower() for x in (t.get("tags") or [])) + " " + str(t.get("category", "")).lower()
    cap = t.get("caption") or {}
    if "darkGrid" in types:
        return "grid-dark"
    if "neon" in tags or float(cap.get("glow") or 0) >= 4:
        return "neon"
    if any(k in tags for k in ("clean", "fade", "aesthetic", "minimal", "delicado", "serifada")):
        return "clean"
    return "glass"


def _sfx_pack(t: dict[str, Any], background: str) -> str:
    niche = f"{t.get('niche', '')} {t.get('category', '')} {' '.join(t.get('tags') or [])}".lower()
    if any(k in niche for k in ("jogo", "gamer", "humor", "meme", "react", "gibi")):
        return "gamer"
    if background == "neon" or "motion" in niche:
        return "neon"
    if background == "clean" or any(k in niche for k in ("beleza", "vlog", "viagem", "lifestyle")):
        return "suave"
    if any(k in niche for k in ("impacto", "vendas", "fitness", "esporte", "treino", "negócio", "negocio")):
        return "impacto"
    return "padrao"


def from_template(t: dict[str, Any] | None) -> dict[str, Any]:
    """Template normalizado (core/templates.normalize) -> tema visual usado pelo Diretor e pelo render."""
    t = t or {}
    cap = t.get("caption") or {}
    hook = (t.get("motion") or {}).get("hook") or {}
    accent = _hex(t.get("accent"), _hex(cap.get("highlight"), "#22D3EE"))
    accent2 = _hex(cap.get("highlight"), accent)
    if accent2 == accent:
        accent2 = _hex(hook.get("bg"), accent)
    if accent2 in ("#FFFFFF", "#000000") or accent2 == accent:
        accent2 = "#22D3EE" if accent != "#22D3EE" else "#A78BFA"
    background = _background(t)
    light = background == "grid-light"
    sans = str(cap.get("font") or "Montserrat Black")
    display = str(hook.get("font") or sans)
    serif = sans if sans in SERIF_FONTS else "Instrument Serif"
    out: dict[str, Any] = {
        "id": str(t.get("id") or "padrao"),
        "name": str(t.get("name") or "Padrão"),
        "palette": {
            "accent": accent,
            "accent2": accent2,
            "text": "#0B0F19" if light else _hex(cap.get("primary"), "#FFFFFF"),
            "muted": "#475569" if light else "#94A3B8",
            "bg": "#F8FAFC" if light else "#0B0F19",
            "surface": "#FFFFFF" if light else "#111827",
            "good": "#22C55E" if light else "#34D399",
            "bad": "#EF4444" if light else "#F87171",
            # texto em cima da cor de destaque (pilula do gancho, numero da lista)
            "on_accent": "#0B0F19" if _lum(accent) > 0.55 else "#FFFFFF",
        },
        "fonts": {"sans": sans, "display": display, "serif": serif,
                  "bold": bool(cap.get("bold", True)), "uppercase": bool(cap.get("uppercase", True))},
        "background": background,
        "radius": 28 if background in ("clean", "glass") else 22,
        "caption": {k: v for k, v in cap.items() if k != "preset"},
        "sfx_pack": _sfx_pack(t, background),
    }
    over = t.get("theme") if isinstance(t.get("theme"), dict) else {}
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **{kk: vv for kk, vv in v.items() if vv is not None}}
        elif k in ("background",) and v in BACKGROUNDS:
            out[k] = v
        elif k == "sfx_pack" and v in SFX_PACKS:
            out[k] = v
        elif k == "radius" and isinstance(v, (int, float)):
            out[k] = int(v)
    return out


def sound(theme: dict[str, Any] | None, moment: str) -> tuple[str, float]:
    """Som e multiplicador de volume do pacote do tema para um momento (hook, item, strike...)."""
    pack = SFX_PACKS.get((theme or {}).get("sfx_pack", "padrao"), SFX_PACKS["padrao"])
    return str(pack.get(moment) or SFX_PACKS["padrao"][moment]), float(pack.get("volume", 1.0))
