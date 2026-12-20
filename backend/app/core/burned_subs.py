"""Legendas que ja vem no video: some com elas para ficar so a legenda do ClipForge.

- Faixas de legenda (soft, .srt/.ass dentro do MP4/MKV): os renders mapeiam so video e audio e usam -sn,
  entao elas nunca passam para o arquivo final.
- Legenda queimada na imagem: amostramos quadros e procuramos uma faixa horizontal (embaixo ou em cima)
  com tracos finos de texto claro/escuro, centralizada, que aparece e muda de um quadro para outro
  (fundo com textura e logos fixos nao mudam assim). Achando, a regiao e apagada com o filtro delogo
  (interpola a partir das bordas) + desfoque, e a nossa legenda entra por cima.

Nao da para "recuperar" o que estava atras do texto: a area fica suavizada. Funciona melhor com legenda
em posicao fixa (o caso mais comum). Legenda que pula pela tela (karaoke central animado) pode escapar.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import cv2
import numpy as np

from . import ffmpeg


def _frames(src: Path, start: float, end: float, n: int = 36, width: int = 480) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(src))
    out = []
    if not cap.isOpened():
        return out
    span = max(0.5, end - start)
    for k in range(n):
        t = start + span * (k + 0.5) / n
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, fr = cap.read()
        if not ok:
            continue
        h, w = fr.shape[:2]
        out.append(cv2.resize(fr, (width, int(h * width / w)), interpolation=cv2.INTER_AREA))
    cap.release()
    return out


def _text_mask(fr: np.ndarray) -> np.ndarray:
    """Tracos finos de alto contraste (letras claras com contorno escuro ou o contrario)."""
    g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
    k = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9))
    top = cv2.morphologyEx(g, cv2.MORPH_TOPHAT, k)
    black = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, k)
    bright = (top > 70) & (g > 170)
    dark = (black > 70) & (g < 70)
    m = (bright | dark).astype(np.uint8)
    # letras juntas formam "palavras": fecha na horizontal
    return cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (7, 3)))


def detect(src: str | Path, start: float = 0.0, end: float | None = None) -> dict[str, Any] | None:
    """Regiao {x, y, w, h} (pixels do video original) da legenda queimada, ou None."""
    src = Path(src)
    info = ffmpeg.probe(src)
    end = end if end is not None else info["duration"]
    frs = _frames(src, start, end)
    if len(frs) < 8:
        return None
    H, W = frs[0].shape[:2]
    masks = np.stack([_text_mask(f) for f in frs])           # n x H x W
    x0, x1 = int(W * 0.08), int(W * 0.92)
    dens = masks[:, :, x0:x1].mean(axis=2)                     # n x H
    present = dens > 0.035
    freq = present.mean(axis=0)                                # por linha
    best = None
    for lo_f, hi_f in ((0.55, 0.97), (0.03, 0.35)):           # embaixo primeiro, depois em cima
        lo, hi = int(H * lo_f), int(H * hi_f)
        md = dens[:, lo:hi].mean(axis=0)
        rows = np.where((freq[lo:hi] > 0.25) & (md > max(0.05, md.max() * 0.35)))[0] + lo
        if len(rows) < 3:
            continue
        # maior grupo continuo de linhas (tolerando buracos pequenos entre 2 linhas de legenda)
        groups, cur = [], [rows[0]]
        for r in rows[1:]:
            if r - cur[-1] <= max(3, H // 60):
                cur.append(r)
            else:
                groups.append(cur)
                cur = [r]
        groups.append(cur)
        g = max(groups, key=len)
        y0, y1 = g[0], g[-1]
        bh = y1 - y0 + 1
        if not (H * 0.02 <= bh <= H * 0.24):
            continue
        band = masks[:, y0:y1 + 1, :]
        per_frame = band.mean(axis=(1, 2))
        on = per_frame > per_frame.max() * 0.25
        if on.mean() < 0.25:
            continue
        # muda entre quadros? (texto novo a cada fala) - textura de fundo e logos ficam iguais
        bf = band[on].astype(np.float32)
        change = np.mean(np.abs(np.diff(bf, axis=0))) / max(1e-6, bf.mean()) if len(bf) > 2 else 0
        cols = band[on].mean(axis=(0, 1))
        idx = np.where(cols > cols.max() * 0.12)[0]
        if not len(idx):
            continue
        cx0, cx1 = int(np.percentile(idx, 1)), int(np.percentile(idx, 99))
        center = (cx0 + cx1) / 2 / W
        # densidade fora da faixa (textura geral da cena): a faixa precisa se destacar
        outside = np.concatenate([dens[:, :max(1, y0 - 4)], dens[:, min(H - 1, y1 + 4):]], axis=1).mean()
        contrast = dens[:, y0:y1 + 1].mean() / max(1e-6, outside)
        score = change * min(contrast, 6)
        strong = (change >= 0.2 and contrast >= 3.5) or (change >= 0.45 and contrast >= 2.2)
        if abs(center - 0.5) > 0.18 or not strong:
            continue
        if best is None or score > best["score"]:
            best = {"y0": y0, "y1": y1, "x0": cx0, "x1": cx1, "score": score, "where": "baixo" if lo_f > 0.5 else "topo"}
    if not best:
        return None
    sx, sy = info["width"] / W, info["height"] / H
    pad_y, pad_x = int(info["height"] * 0.012), int(info["width"] * 0.02)
    x = max(2, int(best["x0"] * sx) - pad_x)
    y = max(2, int(best["y0"] * sy) - pad_y)
    x2 = min(info["width"] - 3, int((best["x1"] + 1) * sx) + pad_x)
    y2 = min(info["height"] - 3, int((best["y1"] + 1) * sy) + pad_y)
    if x2 - x < 20 or y2 - y < 8:
        return None
    return {"x": x, "y": y, "w": x2 - x, "h": y2 - y, "where": best["where"], "score": round(float(best["score"]), 2)}


def clean_filter(box: dict[str, Any]) -> str:
    """Filtro linear (entra em qualquer cadeia): apaga a regiao e suaviza a emenda."""
    return f"delogo=x={box['x']}:y={box['y']}:w={box['w']}:h={box['h']}"
