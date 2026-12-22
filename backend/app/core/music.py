"""Trilhas de fundo criadas por sintese (numpy): sem direitos autorais e sem download.

Na 1a execucao cria assets/music/<clima>/clipforge-<clima>.wav para suspense, calmo, inspirador e energia, em loop
perfeito. Qualquer musica sua colocada em assets/music/<clima>/ entra no mesmo sorteio.
"""
from __future__ import annotations

import threading
import wave
from pathlib import Path

import numpy as np

from ..config import MUSIC_DIR

SR = 44100
MOODS = {"suspense": "Suspense (canal dark)", "calmo": "Calma", "inspirador": "Inspiradora", "energia": "Energia"}
# climas usados pelos estilos do YouTube -> trilha equivalente
ALIAS = {"cinematico": "suspense", "epico": "inspirador", "alegre": "energia", "lofi": "calmo", "podcast": "calmo",
         "humor": "energia"}


def _hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


class _Loop:
    """Buffer circular: o que passa do fim volta para o comeco, entao o loop nao tem emenda."""

    def __init__(self, bpm: float, bars: int):
        self.beat = 60 / bpm
        self.n = int(round(bars * 4 * self.beat * SR))
        self.dry, self.wet = np.zeros((self.n, 2)), np.zeros((self.n, 2))

    def add(self, beat: float, x: np.ndarray, vol: float, pan: float = 0.0, send: float = 0.3) -> None:
        idx = (int(beat * self.beat * SR) + np.arange(len(x))) % self.n
        st = np.stack([x * np.cos((pan + 1) * np.pi / 4), x * np.sin((pan + 1) * np.pi / 4)], 1) * vol
        np.add.at(self.dry, idx, st)
        np.add.at(self.wet, idx, st * send)

    def finish(self, room: float, rms_db: float) -> np.ndarray:
        rng = np.random.default_rng(11)
        m = min(self.n, int(room * SR))
        ir = np.zeros((self.n, 2))
        ir[:m] = rng.standard_normal((m, 2)) * np.exp(-np.arange(m) / SR * 5.5 / room)[:, None]
        spec = np.fft.rfft(ir, axis=0)
        f = np.fft.rfftfreq(self.n, 1 / SR)[:, None]
        spec *= 1 / (1 + (f / 3200) ** 2)                              # sala escura, sem chiado
        wet = np.fft.irfft(np.fft.rfft(self.wet, axis=0) * spec, self.n, axis=0)
        wet *= np.abs(self.dry).max() / max(1e-9, np.abs(wet).max())
        x = self.dry + 0.6 * wet
        x *= 10 ** (rms_db / 20) / max(1e-9, float(np.sqrt((x ** 2).mean())))
        return np.tanh(x * 1.1) / 1.1


def _t(sec: float) -> np.ndarray:
    return np.arange(int(sec * SR)) / SR


def _pad(midi: float, sec: float, bright: int = 5) -> np.ndarray:
    t = _t(sec)
    x = sum(np.sin(2 * np.pi * _hz(midi) * k * (1 + d) * t + k + 90 * d) / k ** 1.7
            for k in range(1, bright + 1) for d in (-0.0022, 0.0019))
    fade = min(sec * 0.4, 1.6)
    return x * np.clip(t / fade, 0, 1) ** 1.5 * np.clip((sec - t) / fade, 0, 1) ** 1.5


def _keys(midi: float, sec: float = 2.4, bright: float = 1.0) -> np.ndarray:
    t, f = _t(sec), _hz(midi)
    x = sum(a * bright ** (k - 1) * np.sin(2 * np.pi * f * k * (1 + 0.0004 * k * k) * t) * np.exp(-t * (1.3 + 1.1 * k))
            for k, a in ((1, 1.0), (2, 0.5), (3, 0.22), (4, 0.12), (5, 0.06)))
    return x * np.clip(t / 0.004, 0, 1) * np.clip((sec - t) / 0.2, 0, 1)


def _bass(midi: float, sec: float) -> np.ndarray:
    t, f = _t(sec), _hz(midi)
    x = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) + 0.12 * np.sin(6 * np.pi * f * t)
    return np.tanh(1.4 * x) * np.clip(t / 0.008, 0, 1) * np.clip((sec - t) / (sec * 0.35), 0, 1)


def _kick(sec: float = 0.35, top: float = 95) -> np.ndarray:
    t = _t(sec)
    return np.sin(2 * np.pi * np.cumsum(44 + top * np.exp(-t * 32)) / SR) * np.exp(-t * 11)


def _hiss(sec: float, decay: float, seed: int) -> np.ndarray:
    x = np.random.default_rng(seed).standard_normal(int(sec * SR))
    return np.diff(x, prepend=0.0) * np.exp(-_t(sec)[: len(x)] * decay)


def suspense() -> np.ndarray:
    lp = _Loop(60, 8)
    bars = [(33, (57, 60, 64)), (33, (57, 60, 65)), (29, (53, 57, 60)), (28, (52, 56, 59))] * 2
    notes = [76, None, 72, None, 77, None, 71, None, 76, 81, None, 72, None, 77, 71, 68]
    for b, (root, chord) in enumerate(bars):
        lp.add(b * 4, _pad(root, 5.0, 4), 0.55, send=0.2)
        for i, m in enumerate(chord):
            lp.add(b * 4, _pad(m, 5.2, 3), 0.13, (i - 1) * 0.5, 0.6)
        lp.add(b * 4, _kick(0.5, 30), 0.5, send=0.35)                  # batida de coracao
        lp.add(b * 4 + 0.32, _kick(0.5, 22), 0.32, send=0.35)
        for i in (0, 1):
            m = notes[(b * 2 + i) % len(notes)]
            if m:
                lp.add(b * 4 + 1 + i * 2, _keys(m, 3.4, 0.7), 0.12, 0.3 - 0.6 * i, 1.4)
    return lp.finish(3.4, -17)


def calmo() -> np.ndarray:
    lp = _Loop(76, 8)
    bars = [(36, (60, 64, 67, 71)), (33, (57, 60, 64, 67)), (29, (57, 60, 65, 69)), (31, (59, 62, 67, 69))] * 2
    for b, (root, ch) in enumerate(bars):
        lp.add(b * 4, _bass(root, 2.6), 0.3, send=0.05)
        for i, m in enumerate(ch):
            lp.add(b * 4, _pad(m, 3.9, 2), 0.07, (i - 1.5) * 0.4, 0.5)
        for i, k in enumerate((0, 1, 2, 3, 2, 1, 3, 2) if b % 2 == 0 else (0, 2, 1, 3, 2, 3, 1, 0)):
            lp.add(b * 4 + i * 0.5, _keys(ch[k] + 12 * (i in (3, 6)), 2.2, 0.75), 0.17 - 0.03 * (i % 2),
                   0.35 * np.sin(i + b), 0.5)
    return lp.finish(2.2, -17)


def inspirador() -> np.ndarray:
    lp = _Loop(100, 16)
    prog = [(36, (60, 64, 67)), (31, (59, 62, 67)), (33, (57, 60, 64)), (29, (57, 60, 65))]
    lead = [79, 76, 74, 76, 74, 71, 67, 71, 72, 76, 74, 72, 69, 72, 77, 76]
    for b in range(16):
        root, ch = prog[b % 4]
        k = min(1.0, 0.55 + 0.06 * (b % 12))                           # cresce e volta
        for i, m in enumerate(ch):
            lp.add(b * 4, _pad(m, 2.9, 4), 0.09 * k, (i - 1) * 0.6, 0.6)
        lp.add(b * 4, _bass(root, 2.2), 0.3 * k, send=0.05)
        for i in range(8):
            lp.add(b * 4 + i * 0.5, _keys(ch[(0, 1, 2, 1, 0, 2, 1, 2)[i]] + 12 * (i % 4 == 2), 1.3), 0.13 * k,
                   -0.3 + 0.08 * i, 0.4)
        if b >= 4:
            for q in (0, 2):
                lp.add(b * 4 + q, _kick(), 0.4 * k, send=0.1)
            lp.add(b * 4 + 1 + 2 * (b % 2), _hiss(0.22, 22, b), 0.05 * k, send=0.8)
        if b >= 8:
            for i in (0, 1):
                lp.add(b * 4 + i * 2, _keys(lead[(b - 8) * 2 + i], 2.6), 0.2, 0.15, 0.9)
    return lp.finish(2.0, -16)


def energia() -> np.ndarray:
    lp = _Loop(120, 16)
    prog = [(33, (69, 72, 76)), (29, (69, 72, 77)), (36, (67, 72, 76)), (31, (67, 71, 74))]
    for b in range(16):
        root, ch = prog[b % 4]
        for q in range(4):
            lp.add(b * 4 + q, _kick(), 0.6, send=0.03)
            lp.add(b * 4 + q + 0.5, _hiss(0.07, 60, b * 4 + q), 0.07, 0.2, 0.05)
            lp.add(b * 4 + q + 0.5, _bass(root, 0.24), 0.36, send=0.03)
            if q % 2:
                lp.add(b * 4 + q, _hiss(0.18, 24, 90 + b + q), 0.11, -0.05, 0.3)
        for i in (0, 0.75, 1.5, 2.5, 3.25):
            m = ch[int(i * 4) % 3]
            lp.add(b * 4 + i, _keys(m, 0.6, 1.1), 0.15, 0.4 if i % 1 else -0.4, 0.5)
        for i, m in enumerate(ch):
            if b >= 8:
                lp.add(b * 4, _pad(m - 12, 2.2, 5), 0.06, (i - 1) * 0.7, 0.4)
    return lp.finish(1.2, -15)


def ensure_music() -> None:
    """Cria as trilhas que faltam (alguns segundos, so na primeira vez)."""
    with _making:
        _make_missing()


_making = threading.Lock()


def _make_missing() -> None:
    for mood in MOODS:
        out = MUSIC_DIR / mood / f"clipforge-{mood}.wav"
        if out.exists():
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        pcm = (np.clip(globals()[mood](), -1, 1) * 32000).astype("<i2")
        tmp = out.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm.tobytes())
        tmp.replace(out)


def folder(mood: str) -> Path:
    """Pasta da trilha do app para o clima (os nomes dos estilos do YouTube caem na mais parecida)."""
    mood = ALIAS.get(mood, mood)
    return MUSIC_DIR / (mood if mood in MOODS else "calmo")
