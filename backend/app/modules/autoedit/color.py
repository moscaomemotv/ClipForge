"""Correcao de cor automatica: mede exposicao, contraste e balanco de branco
em frames amostrados (OpenCV) e gera filtros do FFmpeg."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ...config import LUTS_DIR
from ...core import ffmpeg


def analyze(src: Path, samples: int = 14) -> dict[str, float]:
    import cv2

    cap = cv2.VideoCapture(str(src))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    ys, stds, means = [], [], []
    for i in range(samples):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (i + 0.5) / samples))
        ok, frame = cap.read()
        if not ok:
            continue
        small = cv2.resize(frame, (320, int(320 * frame.shape[0] / frame.shape[1])))
        f = small.astype(np.float32) / 255.0
        y = 0.114 * f[..., 0] + 0.587 * f[..., 1] + 0.299 * f[..., 2]
        ys.append(float(y.mean()))
        stds.append(float(y.std()))
        # gray world so nos tons medios (ignora estourados e pretos)
        m = (y > 0.15) & (y < 0.85)
        if m.sum() > 100:
            means.append([float(f[..., c][m].mean()) for c in (2, 1, 0)])  # R, G, B
    cap.release()
    if not ys:
        return {"luma": 0.45, "contrast": 0.2, "r": 1.0, "g": 1.0, "b": 1.0}
    rgb = np.mean(means, axis=0) if means else np.array([0.5, 0.5, 0.5])
    return {"luma": float(np.mean(ys)), "contrast": float(np.mean(stds)),
            "r": float(rgb[0]), "g": float(rgb[1]), "b": float(rgb[2])}


def build_filter(stats: dict[str, float], opts: dict[str, Any], cwd: Path) -> tuple[str, dict[str, Any]]:
    strength = float(opts.get("strength", 1.0))
    luma = max(0.05, stats["luma"])
    gamma = float(np.clip(np.log(0.46) / np.log(luma), 0.8, 1.35))
    gamma = 1 + (gamma - 1) * strength
    contrast = float(np.clip(0.2 / max(0.05, stats["contrast"]), 0.92, 1.2))
    contrast = 1 + (contrast - 1) * strength
    sat = float(opts.get("saturation", 1.12))
    gray = (stats["r"] + stats["g"] + stats["b"]) / 3
    wb = float(opts.get("white_balance", 0.7)) * strength
    gains = [float(np.clip(1 + wb * (gray / max(1e-3, c) - 1), 0.88, 1.12))
             for c in (stats["r"], stats["g"], stats["b"])]
    temp = float(opts.get("temperature", 0))  # -1 (frio) .. +1 (quente)
    if temp:
        gains[0] *= 1 + 0.06 * temp
        gains[2] *= 1 - 0.06 * temp
    filters = [
        f"colorchannelmixer=rr={gains[0]:.4f}:gg={gains[1]:.4f}:bb={gains[2]:.4f}",
        f"eq=gamma={1 / gamma:.4f}:contrast={contrast:.4f}:saturation={sat:.3f}",
    ]
    lut = opts.get("lut")
    if lut:
        lut_path = (LUTS_DIR / Path(lut).name)
        if lut_path.exists():
            filters.append(f"lut3d='{ffmpeg.filter_path(lut_path, cwd)}'")
    params = {"gamma": round(1 / gamma, 3), "contrast": round(contrast, 3), "saturation": sat,
              "gains": [round(g, 3) for g in gains], "lut": lut or None, "measured": stats}
    return ",".join(filters), params


def list_luts() -> list[str]:
    return sorted(p.name for p in LUTS_DIR.glob("*.cube"))
