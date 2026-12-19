"""Reframe inteligente 16:9 -> 9:16 seguindo o rosto (OpenCV).

Gera uma trilha suave de posicoes X do recorte e escreve um arquivo de comandos
para o filtro `sendcmd` do FFmpeg, que move o `crop` ao longo do clipe.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

_cascades: dict[str, Any] = {}


def _cascade(name: str):
    import cv2

    if name not in _cascades:
        _cascades[name] = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / name))
    return _cascades[name]


def detect_faces(frame) -> list[tuple[int, int, int, int]]:
    import cv2

    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    gray = cv2.equalizeHist(gray)
    h = gray.shape[0]
    min_size = (max(24, h // 14), max(24, h // 14))
    faces = list(_cascade("haarcascade_frontalface_default.xml").detectMultiScale(
        gray, scaleFactor=1.15, minNeighbors=6, minSize=min_size))
    if not faces:
        faces = list(_cascade("haarcascade_profileface.xml").detectMultiScale(
            gray, scaleFactor=1.15, minNeighbors=5, minSize=min_size))
    return [tuple(map(int, f)) for f in faces]


def track_centers(src: Path, start: float, end: float, samples_per_sec: float = 5.0,
                  on_progress=None) -> tuple[list[tuple[float, float | None]], int, int]:
    """Retorna [(t_relativo, centro_x_normalizado | None)], largura, altura."""
    import cv2

    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    step = max(1, int(round(fps / samples_per_sec)))
    total = int((end - start) * fps)
    scale = 640 / w if w > 640 else 1.0
    res: list[tuple[float, float | None]] = []
    prev: float | None = None
    for i in range(total):
        if i % step:
            if not cap.grab():
                break
            continue
        ok, frame = cap.read()
        if not ok:
            break
        if scale != 1.0:
            frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        faces = detect_faces(frame)
        cx = None
        if faces:
            fw = frame.shape[1]
            def key(f):
                c = (f[0] + f[2] / 2) / fw
                area = f[2] * f[3]
                return area * (1.5 if prev is not None and abs(c - prev) < 0.12 else 1.0)
            fx, fy, fw_, fh_ = max(faces, key=key)
            cx = (fx + fw_ / 2) / fw
            prev = cx
        res.append((i / fps, cx))
        if on_progress and total:
            on_progress(i / total)
    cap.release()
    return res, w, h


def smooth_track(samples: list[tuple[float, float | None]], duration: float, rate: float = 15.0,
                 deadzone: float = 0.06, alpha: float = 0.18) -> tuple[np.ndarray, np.ndarray, float]:
    """Interpola, aplica zona morta (camera parada) e suavizacao exponencial."""
    found = [(t, c) for t, c in samples if c is not None]
    coverage = len(found) / max(1, len(samples))
    times = np.arange(0, max(duration, 1 / rate), 1 / rate)
    if not found:
        return times, np.full_like(times, 0.5), 0.0
    ft = np.array([t for t, _ in found])
    fc = np.array([c for _, c in found])
    raw = np.interp(times, ft, fc)
    # mediana movel tira detecoes falsas isoladas
    k = 7
    pad = np.pad(raw, (k // 2, k // 2), mode="edge")
    med = np.array([np.median(pad[i:i + k]) for i in range(len(raw))])
    out = np.empty_like(med)
    target = cur = med[0]
    for i, v in enumerate(med):
        if abs(v - target) > deadzone:
            target = v
        cur = cur + alpha * (target - cur)
        out[i] = cur
    return times, out, coverage


def sendcmd_script(times: np.ndarray, centers: np.ndarray, src_w: int, crop_w: int) -> str:
    lines, last = [], None
    for t, c in zip(times, centers):
        x = int(round(np.clip(c * src_w - crop_w / 2, 0, src_w - crop_w)))
        x -= x % 2
        if x != last:
            lines.append(f"{t:.3f} crop x {x};")
            last = x
    return "\n".join(lines) + "\n"


def initial_x(centers: np.ndarray, src_w: int, crop_w: int) -> int:
    c = float(centers[0]) if len(centers) else 0.5
    x = int(round(np.clip(c * src_w - crop_w / 2, 0, src_w - crop_w)))
    return x - x % 2
