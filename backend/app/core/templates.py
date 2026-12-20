"""Templates visuais (legenda + motions + enquadramento) lidos da pasta /templates.

Cada template e um arquivo JSON (veja templates/README.md). Arquivos que comecam com "_"
sao ignorados. Para criar um template novo basta soltar um .json na pasta: ele aparece na
galeria na proxima vez que a interface pedir /api/templates (nao precisa reiniciar).
"""
from __future__ import annotations

import copy
import json
import logging
import re
from pathlib import Path
from typing import Any

from .. import config
from .subtitles import DEFAULT_STYLE

log = logging.getLogger("clipforge.templates")

REFRAMES = ("auto", "center", "fit", "split")
ZOOM_MODES = ("none", "punch", "pulse", "push", "drift")
TRANSITIONS = ("none", "flash", "glow")
HOOK_STYLES = ("box", "plain", "glow")
LAYER_TYPES = ("darkGrid", "neonTitle", "neonIcons", "lineChart", "splitCompare", "numberedList", "scriptCard")

DEFAULT_MOTION: dict[str, Any] = {
    "zoom": {"mode": "none", "intensity": 1.0, "interval": 3.0},
    "transition": {"type": "none", "intensity": 0.5},
    "progress_bar": {"enabled": False, "color": "#FFFFFF", "height": 10, "position": "bottom"},
    "hook": {"enabled": False, "text": "auto", "duration": 3.0, "style": "box", "bg": "#FFE600",
             "color": "#000000", "font": "Montserrat Black", "size": 60, "position_v": 10, "uppercase": True},
}

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def deep_merge(base: dict[str, Any], over: dict[str, Any] | None) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if v is None:
            continue
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _num(v: Any, lo: float, hi: float, default: float) -> float:
    try:
        return max(lo, min(hi, float(v)))
    except (TypeError, ValueError):
        return default


def _color(v: Any, default: str) -> str:
    return v if isinstance(v, str) and _HEX.match(v) else default


def normalize_motion(m: dict[str, Any] | None) -> dict[str, Any]:
    """Completa e limita os valores de motion (protege o ffmpeg de valores absurdos)."""
    m = deep_merge(DEFAULT_MOTION, m)
    z, tr, pb, hk = m["zoom"], m["transition"], m["progress_bar"], m["hook"]
    z["mode"] = z.get("mode") if z.get("mode") in ZOOM_MODES else "none"
    z["intensity"] = _num(z.get("intensity"), 0, 2, 1.0)
    z["interval"] = _num(z.get("interval"), 1.0, 20, 3.0)
    tr["type"] = tr.get("type") if tr.get("type") in TRANSITIONS else "none"
    tr["intensity"] = _num(tr.get("intensity"), 0, 1, 0.5)
    pb["enabled"] = bool(pb.get("enabled"))
    pb["color"] = _color(pb.get("color"), "#FFFFFF")
    pb["height"] = int(_num(pb.get("height"), 2, 60, 10))
    pb["position"] = "top" if pb.get("position") == "top" else "bottom"
    hk["enabled"] = bool(hk.get("enabled"))
    hk["text"] = str(hk.get("text") or "auto")[:140]
    hk["duration"] = _num(hk.get("duration"), 0.5, 15, 3.0)
    hk["style"] = hk.get("style") if hk.get("style") in HOOK_STYLES else "box"
    hk["bg"] = _color(hk.get("bg"), "#FFE600")
    hk["color"] = _color(hk.get("color"), "#000000")
    hk["size"] = int(_num(hk.get("size"), 20, 160, 60))
    hk["position_v"] = _num(hk.get("position_v"), 0, 60, 10)
    hk["uppercase"] = bool(hk.get("uppercase", True))
    return m


def normalize_layers(layers: Any) -> list[dict[str, Any]]:
    """Camadas do motor de motion graphics (Remotion). Tipos desconhecidos sao descartados."""
    return [dict(x) for x in (layers or []) if isinstance(x, dict) and x.get("type") in LAYER_TYPES][:12]


def normalize_slot(slot: Any) -> dict[str, Any] | None:
    """Retangulo onde o video entra (canvas 1080x1920). None = tela cheia."""
    if not isinstance(slot, dict):
        return None
    try:
        x, y = _num(slot.get("x"), 0, 1078, 0), _num(slot.get("y"), 0, 1918, 0)
        w, h = _num(slot.get("w"), 80, 1080 - x, 1080), _num(slot.get("h"), 80, 1920 - y, 1920)
    except Exception:  # noqa: BLE001
        return None
    out = {"x": int(x), "y": int(y), "w": int(w), "h": int(h), "radius": int(_num(slot.get("radius"), 0, 200, 0))}
    if isinstance(slot.get("border"), str) and _HEX.match(slot["border"]):
        out["border"] = slot["border"]
    return out


def normalize(t: dict[str, Any], fallback_id: str = "") -> dict[str, Any]:
    tid = re.sub(r"[^a-z0-9-]+", "-", str(t.get("id") or fallback_id).lower()).strip("-") or "template"
    caption = {k: v for k, v in (t.get("caption") or {}).items() if k in DEFAULT_STYLE or k == "glow"}
    return {
        "id": tid,
        "name": str(t.get("name") or tid),
        "niche": str(t.get("niche") or t.get("category") or "Outros"),
        "category": str(t.get("category") or "Outros"),
        "description": str(t.get("description") or ""),
        "tags": [str(x) for x in t.get("tags") or []][:6],
        "accent": _color(t.get("accent"), caption.get("highlight", "#22D3EE")),
        "reframe": t.get("reframe") if t.get("reframe") in REFRAMES else "auto",
        "caption": {**DEFAULT_STYLE, "glow": 0, **caption, "preset": f"tpl:{tid}"},
        "motion": normalize_motion(t.get("motion")),
        "layers": normalize_layers(t.get("layers")),
        "slot": normalize_slot((t.get("layout") or {}).get("video")),
        "sample": str(t.get("sample") or ""),
        "reference": t.get("reference") or None,
        "theme": t.get("theme") if isinstance(t.get("theme"), dict) else None,   # Diretor: ver core/theme.py
    }


def template_dir() -> Path:
    return config.TEMPLATES_DIR


def load_all() -> list[dict[str, Any]]:
    out = []
    for f in sorted(template_dir().glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            out.append(normalize(json.loads(f.read_text(encoding="utf-8")), f.stem))
        except Exception as e:  # noqa: BLE001 - um JSON quebrado nao derruba a galeria
            log.warning("template invalido %s: %s", f.name, e)
    return out


def get(template_id: str) -> dict[str, Any] | None:
    return next((t for t in load_all() if t["id"] == template_id), None)


def resolve(template_id: str | None, caption: dict[str, Any] | None = None,
            motion: dict[str, Any] | None = None, reframe: str | None = None) -> dict[str, Any]:
    """Template salvo + ajustes feitos na interface -> configuracao final de render."""
    base = get(template_id) if template_id else None
    if base is None:
        return {"caption": caption, "motion": normalize_motion(motion), "reframe": reframe or "auto",
                "layers": [], "slot": None}
    cap = {**base["caption"], **{k: v for k, v in (caption or {}).items() if v is not None}}
    cap["preset"] = base["caption"]["preset"]
    return {"caption": cap, "motion": normalize_motion(deep_merge(base["motion"], motion)),
            "reframe": reframe if reframe in REFRAMES else base["reframe"],
            "layers": base["layers"], "slot": base["slot"]}


def save(t: dict[str, Any]) -> dict[str, Any]:
    """Grava um template (ex.: ajustes salvos pela interface ou um clone de referencia)."""
    norm = normalize(t)
    data = {k: norm[k] for k in ("id", "name", "niche", "category", "description", "tags", "accent", "reframe", "motion")}
    data["caption"] = {k: v for k, v in norm["caption"].items() if k != "preset"}
    if norm["layers"]:
        data["layers"] = norm["layers"]
    if norm["slot"]:
        data["layout"] = {"video": norm["slot"]}
    if norm["sample"]:
        data["sample"] = norm["sample"]
    if norm["reference"]:
        data["reference"] = norm["reference"]
    if norm.get("theme"):
        data["theme"] = norm["theme"]
    path = template_dir() / f"{norm['id']}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return norm
