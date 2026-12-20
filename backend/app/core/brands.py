"""Perfis de Marca: paleta, fonte, logo/marca d'agua e volume padrao por canal/cliente.

Ficam em data/brands.json (local-first). A interface aplica cores/fonte no template com 1 clique;
no render entram a marca d'agua e o alvo de loudness.
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

from .. import config

PATH = config.DATA_DIR / "brands.json"
POSITIONS = ("top-left", "top-right", "bottom-left", "bottom-right")
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")

DEFAULT: dict[str, Any] = {
    "name": "Minha marca", "primary": "#FFFFFF", "highlight": "#22D3EE", "accent": "#A855F7",
    "font": "Montserrat Black", "logo": None, "logo_position": "top-right", "logo_opacity": 0.85,
    "logo_size": 14, "lufs": -14.0, "handle": "",
}


def _clean(b: dict[str, Any]) -> dict[str, Any]:
    out = {**DEFAULT, **{k: v for k, v in b.items() if k in DEFAULT or k == "id"}}
    for k in ("primary", "highlight", "accent"):
        if not (isinstance(out[k], str) and _HEX.match(out[k])):
            out[k] = DEFAULT[k]
    out["logo_position"] = out["logo_position"] if out["logo_position"] in POSITIONS else "top-right"
    out["logo_opacity"] = max(0.1, min(1.0, float(out["logo_opacity"])))
    out["logo_size"] = max(4.0, min(40.0, float(out["logo_size"])))
    out["lufs"] = max(-24.0, min(-8.0, float(out["lufs"])))
    out["name"] = str(out["name"])[:60] or "Marca"
    if out["logo"] and not str(out["logo"]).startswith("/files/assets/"):
        out["logo"] = None
    out["id"] = out.get("id") or uuid.uuid4().hex[:10]
    return out


def load_all() -> list[dict[str, Any]]:
    try:
        return [_clean(b) for b in json.loads(PATH.read_text(encoding="utf-8"))]
    except (FileNotFoundError, ValueError):
        return []


def _write(items: list[dict[str, Any]]) -> None:
    PATH.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def get(brand_id: str | None) -> dict[str, Any] | None:
    return next((b for b in load_all() if b["id"] == brand_id), None) if brand_id else None


def save(b: dict[str, Any]) -> dict[str, Any]:
    b = _clean(b)
    items = [x for x in load_all() if x["id"] != b["id"]] + [b]
    _write(items)
    return b


def delete(brand_id: str) -> bool:
    items = load_all()
    keep = [x for x in items if x["id"] != brand_id]
    _write(keep)
    return len(keep) != len(items)


def logo_path(brand: dict[str, Any] | None):
    if not brand or not brand.get("logo"):
        return None
    p = (config.DATA_DIR / brand["logo"].removeprefix("/files/")).resolve()
    return p if p.is_file() and config.DATA_DIR in p.parents else None
