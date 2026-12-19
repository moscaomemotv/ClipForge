"""Gera LUTs .cube basicas (gratuitas) na primeira execucao.

Voce pode jogar qualquer .cube em assets/luts que ele aparece na UI.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..config import LUTS_DIR


def _smooth(x: np.ndarray, amount: float) -> np.ndarray:
    """Curva em S (contraste) com intensidade `amount`."""
    s = x * x * (3 - 2 * x)
    return x + (s - x) * amount


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def _looks():
    def teal_orange(rgb):
        y = _luma(rgb)[..., None]
        shadows = np.clip(1 - y * 2, 0, 1)
        highs = np.clip(y * 2 - 1, 0, 1)
        out = rgb + shadows * np.array([-0.04, 0.02, 0.06]) + highs * np.array([0.06, 0.02, -0.05])
        return _smooth(np.clip(out, 0, 1), 0.35)

    def warm(rgb):
        return _smooth(np.clip(rgb * np.array([1.06, 1.01, 0.92]) + 0.01, 0, 1), 0.2)

    def cool(rgb):
        return _smooth(np.clip(rgb * np.array([0.94, 1.0, 1.07]), 0, 1), 0.2)

    def vibrant(rgb):
        y = _luma(rgb)[..., None]
        return _smooth(np.clip(y + (rgb - y) * 1.35, 0, 1), 0.25)

    def film_bw(rgb):
        y = _smooth(_luma(rgb), 0.5)[..., None]
        return np.repeat(np.clip(y * 0.96 + 0.02, 0, 1), 3, axis=-1)

    def clean_bright(rgb):
        return np.clip(rgb ** 0.9 * 1.02, 0, 1)

    return {"Cinematico_TealOrange": teal_orange, "Quente": warm, "Frio": cool,
            "Vibrante": vibrant, "PretoBranco_Filme": film_bw, "Claro_Limpo": clean_bright}


def write_cube(path: Path, fn, size: int = 33) -> None:
    g = np.linspace(0, 1, size)
    # ordem .cube: R varia mais rapido, depois G, depois B
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")
    rgb = np.stack([r, gg, b], axis=-1).reshape(-1, 3)
    out = np.clip(fn(rgb), 0, 1)
    lines = [f'TITLE "{path.stem}"', f"LUT_3D_SIZE {size}", "DOMAIN_MIN 0 0 0", "DOMAIN_MAX 1 1 1"]
    lines += [f"{x:.6f} {y:.6f} {z:.6f}" for x, y, z in out]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def ensure_luts() -> None:
    if any(LUTS_DIR.glob("*.cube")):
        return
    for name, fn in _looks().items():
        write_cube(LUTS_DIR / f"{name}.cube", fn)
