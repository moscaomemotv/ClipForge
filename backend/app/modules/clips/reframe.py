"""Reframe inteligente 16:9 -> 9:16 com "camera virtual" (OpenCV).

Como um operador de camera profissional:
- detecta as trocas de cena do video original e, nelas, troca o enquadramento junto (corte limpo,
  nunca uma panoramica atravessando o corte);
- dentro de cada cena a camera fica PARADA enquanto o rosto estiver na zona confortavel do quadro;
- quando o rosto sai dessa zona (ou outra pessoa vira o foco), faz um movimento curto com
  aceleracao e desaceleracao suaves (easing), comecando um pouco antes (o video ja e conhecido);
- detecções falsas isoladas sao ignoradas (mediana + persistencia);
- cenas sem rosto (b-roll, plano geral) ficam centralizadas.

A trilha final tem uma posicao por frame e vira um arquivo de comandos para o filtro `sendcmd`
do FFmpeg, que move o `crop` frame a frame (antes era 15x por segundo, o que dava "degraus").
"""
from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ...config import ASSETS_DIR

log = logging.getLogger("clipforge.reframe")
_cascades: dict[str, Any] = {}
_local = threading.local()     # o detector guarda estado; cada thread usa o seu

SAMPLES_PER_SEC = 6.0      # deteccao de rosto (cara); a troca de cena e medida em todo frame
CUT_THRESHOLD = 0.45       # distancia de histograma (0..1) que conta como troca de cena
MIN_SHOT = 0.4             # s; cenas menores que isso sao juntadas na anterior


def _cascade(name: str):
    import cv2

    if name not in _cascades:
        _cascades[name] = cv2.CascadeClassifier(str(Path(cv2.data.haarcascades) / name))
    return _cascades[name]


YUNET = ASSETS_DIR / "vision" / "face_detection_yunet_2023mar.onnx"
FACE_SCORE = 0.7
FACE_MAX_SIDE = 640        # quadros maiores sao reduzidos antes: em video em pe, 960 levava o dobro do tempo


def _yunet():
    """Detector YuNet, ou None se o modelo ou o OpenCV nao ajudarem (ai vale o Haar)."""
    import cv2

    if not hasattr(_local, "yunet"):
        try:
            # pelo conteudo, e nao pelo caminho: o OpenCV no Windows nao abre pastas com acento
            model = np.frombuffer(YUNET.read_bytes(), np.uint8)
            _local.yunet = cv2.FaceDetectorYN.create("onnx", model, np.zeros(0, np.uint8), (320, 320), FACE_SCORE)
        except Exception:  # noqa: BLE001
            log.warning("YuNet indisponivel; usando o detector Haar", exc_info=True)
            _local.yunet = None
    return _local.yunet


def detect_faces(frame) -> list[tuple[int, int, int, int]]:
    """Rostos do quadro (BGR) como (x, y, largura, altura), sempre dentro da imagem."""
    import cv2

    net = _yunet()
    if net is None:
        return _detect_haar(frame)
    h, w = frame.shape[:2]
    k = min(1.0, FACE_MAX_SIDE / max(h, w))
    small = cv2.resize(frame, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else frame
    net.setInputSize((small.shape[1], small.shape[0]))
    found = net.detect(small)[1]
    out = []
    for f in found if found is not None else []:
        x0, y0 = max(0, int(f[0] / k)), max(0, int(f[1] / k))
        x1, y1 = min(w, int((f[0] + f[2]) / k)), min(h, int((f[1] + f[3]) / k))
        if x1 > x0 and y1 > y0:
            out.append((x0, y0, x1 - x0, y1 - y0))
    return out


def _detect_haar(frame) -> list[tuple[int, int, int, int]]:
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


@dataclass
class Analysis:
    fps: float
    n_frames: int
    width: int
    height: int
    samples: list[tuple[int, float | None]] = field(default_factory=list)   # (frame, centro_x 0..1 | None)
    cuts: list[int] = field(default_factory=list)                           # frames onde comeca cada cena (inclui 0)

    @property
    def coverage(self) -> float:
        return sum(c is not None for _, c in self.samples) / max(1, len(self.samples))


def _hist(frame):
    import cv2

    small = cv2.resize(frame, (64, 36), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1, 2], None, [8, 4, 4], [0, 180, 0, 256, 0, 256])
    return cv2.normalize(hist, hist).flatten()


def analyze(src: Path, start: float, end: float, on_progress=None) -> Analysis:
    """Le o trecho uma vez: rosto a cada ~1/6 s e troca de cena em todo frame."""
    import cv2

    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    total = max(1, int(round((end - start) * fps)))
    step = max(1, int(round(fps / SAMPLES_PER_SEC)))
    scale = 640 / w if w > 640 else 1.0
    a = Analysis(fps=fps, n_frames=total, width=w, height=h, cuts=[0])
    prev_hist = None
    prev_c: float | None = None
    since_cut = 0
    for i in range(total):
        ok, frame = cap.read()
        if not ok:
            a.n_frames = max(1, i)
            break
        hist = _hist(frame)
        is_cut = False
        if prev_hist is not None:
            d = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_BHATTACHARYYA)
            if d > CUT_THRESHOLD and (i - a.cuts[-1]) >= MIN_SHOT * fps:
                a.cuts.append(i)
                is_cut = True
                prev_c = None
                since_cut = 0
        prev_hist = hist
        if since_cut % step == 0 or is_cut:
            if scale != 1.0:
                frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
            faces = detect_faces(frame)
            cx = None
            if faces:
                fw = frame.shape[1]

                def key(f, fw=fw, prev=prev_c):
                    c = (f[0] + f[2] / 2) / fw
                    area = f[2] * f[3]
                    # mantem a mesma pessoa: so troca de foco se a outra for bem maior
                    return area * (1.8 if prev is not None and abs(c - prev) < 0.12 else 1.0)

                fx, _, fw_, _ = max(faces, key=key)
                cx = (fx + fw_ / 2) / fw
                prev_c = cx
            a.samples.append((i, cx))
        since_cut += 1
        if on_progress and i % 15 == 0:
            on_progress(i / total)
    cap.release()
    return a


def _ease(u: np.ndarray) -> np.ndarray:
    """smootherstep: velocidade zero no inicio e no fim do movimento (sem tranco)."""
    u = np.clip(u, 0.0, 1.0)
    return u * u * u * (u * (u * 6 - 15) + 10)


def _rolling_median(v: np.ndarray, k: int) -> np.ndarray:
    if len(v) < 3 or k < 3:
        return v.copy()
    k = k | 1
    pad = np.pad(v, (k // 2, k // 2), mode="edge")
    return np.array([np.median(pad[i:i + k]) for i in range(len(v))])


def _plan_shot(st: np.ndarray, sc: np.ndarray, a0: float, b0: float, crop_frac: float) -> list[tuple[float, float]]:
    """Keyframes (t, centro) de uma cena. st/sc = tempos e centros ja filtrados."""
    dz = max(0.035, crop_frac * 0.2)               # zona confortavel: rosto ate 20% do quadro fora do centro
    if len(sc) == 0:
        return [(a0, 0.5)]
    if float(sc.max() - sc.min()) <= dz * 1.2:      # pessoa quase parada: plano fixo (o mais profissional)
        return [(a0, float(np.median(sc)))]
    head = sc[st <= a0 + 1.0]
    cam = float(np.median(head if len(head) else sc[:1]))
    keys = [(a0, cam)]
    busy_until = a0
    for j in range(len(st)):
        t = st[j]
        if t < busy_until or abs(sc[j] - cam) <= dz:
            continue
        ahead = sc[(st >= t) & (st <= t + 0.6)]
        side = np.sign(sc[j] - cam)
        if len(ahead) and np.median(ahead) * side - cam * side <= dz * 0.6:
            continue                                # saida passageira: a camera nao corre atras
        target = float(np.median(sc[(st >= t) & (st <= t + 1.0)]))
        dist = abs(target - cam)
        dur = float(np.clip(0.45 + 2.2 * dist, 0.5, 1.4))
        t0 = max(busy_until, keys[-1][0], t - 0.25)  # antecipa um pouco o movimento
        t1 = min(b0, t0 + dur)
        if t1 - t0 < 0.15:
            continue
        keys += [(t0, cam), (t1, target)]
        cam, busy_until = target, t1
    return keys


def plan_camera(a: Analysis, crop_frac: float) -> tuple[np.ndarray, np.ndarray, float]:
    """Trilha da camera: tempos (1 por frame) e centro X normalizado de cada frame."""
    n = max(1, a.n_frames)
    times = np.arange(n) / a.fps
    centers = np.full(n, 0.5)
    half = crop_frac / 2
    bounds = a.cuts + [n]
    for k in range(len(a.cuts)):
        f0, f1 = bounds[k], bounds[k + 1]
        if f1 <= f0:
            continue
        samp = [(f, c) for f, c in a.samples if f0 <= f < f1]
        found = [(f, c) for f, c in samp if c is not None]
        if not found or len(found) < max(2, 0.3 * len(samp)):
            keys = [(f0 / a.fps, 0.5)]               # cena sem rosto confiavel: centro fixo
        else:
            ft = np.array([f for f, _ in found], float) / a.fps
            fc = np.array([c for _, c in found], float)
            st = np.array([f for f, _ in samp], float) / a.fps
            sc = np.interp(st, ft, fc)
            sc = _rolling_median(sc, int(SAMPLES_PER_SEC))   # ~1 s
            keys = _plan_shot(st, sc, f0 / a.fps, (f1 - 1) / a.fps, crop_frac)
        seg_t = times[f0:f1]
        seg = np.full(len(seg_t), keys[0][1])
        for (t0, c0), (t1, c1) in zip(keys, keys[1:]):
            if t1 <= t0:
                continue
            u = (seg_t - t0) / (t1 - t0)
            m = seg_t >= t0
            seg[m] = c0 + (c1 - c0) * _ease(u[m])
        centers[f0:f1] = np.clip(seg, half, 1 - half)
    return times, centers, a.coverage


def sendcmd_script(times: np.ndarray, centers: np.ndarray, src_w: int, crop_w: int) -> str:
    lines, last = [], None
    for t, c in zip(times, centers):
        x = int(round(np.clip(c * src_w - crop_w / 2, 0, src_w - crop_w)))
        x -= x % 2
        if x != last:
            lines.append(f"{max(0.0, t - 0.001):.4f} crop x {x};")
            last = x
    return "\n".join(lines) + "\n"


def initial_x(centers: np.ndarray, src_w: int, crop_w: int) -> int:
    c = float(centers[0]) if len(centers) else 0.5
    x = int(round(np.clip(c * src_w - crop_w / 2, 0, src_w - crop_w)))
    return x - x % 2


def camera_stats(times: np.ndarray, centers: np.ndarray, cuts: list[int]) -> dict[str, float]:
    """Diagnostico: maior salto por frame fora das trocas de cena (deve ser pequeno)."""
    if len(centers) < 2:
        return {"max_step": 0.0, "moves": 0}
    d = np.abs(np.diff(centers))
    for c in cuts[1:]:
        if 0 < c <= len(d):
            d[c - 1] = 0
    moving = d > 1e-5
    moves = int(np.sum(moving[1:] & ~moving[:-1]) + (1 if moving[0] else 0))
    return {"max_step": float(d.max()), "moves": moves}
