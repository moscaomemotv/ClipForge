"""Biblioteca de efeitos sonoros gerados por sintese (numpy), sem direitos autorais.

Na 1a execucao cria assets/sfx/*.wav (whoosh, swipe, pop, ding, boom, riser, click, glitch,
bass_drop, shutter, cash, tick, alarm, notify, sparkle, pen). Qualquer .wav/.mp3 que voce colocar em assets/sfx tambem aparece e pode
ser usado nos estilos (o nome do arquivo e o id).
"""
from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

from ..config import SFX_DIR

SR = 48000
EXTS = {".wav", ".mp3", ".m4a", ".ogg"}


def _env(n: int, attack: float, release: float) -> np.ndarray:
    t = np.linspace(0, 1, n)
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    r = np.clip((1 - t) / max(release, 1e-4), 0, 1)
    return a * r


def _lowpass_sweep(x: np.ndarray, cutoff: np.ndarray) -> np.ndarray:
    """Passa-baixa de 1 polo com frequencia de corte variando no tempo."""
    alpha = 1 - np.exp(-2 * np.pi * np.clip(cutoff, 20, SR / 2.2) / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc += alpha[i] * (x[i] - acc)
        y[i] = acc
    return y


def _noise(n: int, seed: int) -> np.ndarray:
    return np.random.default_rng(seed).standard_normal(n)


def _stereo(mono: np.ndarray, pan: np.ndarray | float = 0.0) -> np.ndarray:
    pan = np.broadcast_to(np.asarray(pan, dtype=float), mono.shape)
    left = mono * np.cos((pan + 1) * np.pi / 4)
    right = mono * np.sin((pan + 1) * np.pi / 4)
    return np.stack([left, right], axis=1)


def whoosh(d: float = 0.7, seed: int = 1) -> np.ndarray:
    n = int(SR * d)
    t = np.linspace(0, 1, n)
    bell = np.sin(np.pi * t) ** 2
    x = _lowpass_sweep(_noise(n, seed), 300 + 5200 * bell)
    x -= _lowpass_sweep(x, np.full(n, 180.0))          # tira o grave embolado
    return _stereo(x * bell, pan=np.linspace(-0.7, 0.7, n))


def swipe() -> np.ndarray:
    return whoosh(0.28, seed=2)


def pop() -> np.ndarray:
    n = int(SR * 0.12)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 28) + 260
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 38)
    return _stereo(x)


def ding() -> np.ndarray:
    n = int(SR * 1.4)
    t = np.arange(n) / SR
    x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * k)
            for f, a, k in ((1318, 1.0, 3.2), (2637, 0.45, 5.0), (3951, 0.22, 7.5), (5274, 0.1, 9.0)))
    return _stereo(x * _env(n, 0.002, 1.0))


def boom() -> np.ndarray:
    n = int(SR * 1.6)
    t = np.arange(n) / SR
    f = 38 + 70 * np.exp(-t * 9)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 2.6)
    hit = _lowpass_sweep(_noise(n, 3), np.full(n, 900.0)) * np.exp(-t * 18) * 0.8
    return _stereo(np.tanh(1.6 * (body + hit)))


def bass_drop() -> np.ndarray:
    n = int(SR * 2.0)
    t = np.arange(n) / SR
    f = 120 * np.exp(-t * 1.8) + 32
    x = np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.01, 0.6)
    return _stereo(np.tanh(2.2 * x))


def riser(d: float = 2.2) -> np.ndarray:
    n = int(SR * d)
    t = np.linspace(0, 1, n)
    tone = np.sin(2 * np.pi * np.cumsum(220 + 1400 * t ** 2) / SR) * 0.35
    air = _lowpass_sweep(_noise(n, 4), 400 + 9000 * t ** 2) * 0.9
    return _stereo((tone + air) * t ** 1.7 * _env(n, 0.05, 0.03))


def click() -> np.ndarray:
    n = int(SR * 0.04)
    t = np.arange(n) / SR
    x = _noise(n, 5) * np.exp(-t * 260)
    x -= _lowpass_sweep(x, np.full(n, 1500.0))
    return _stereo(x)


def glitch() -> np.ndarray:
    rng = np.random.default_rng(6)
    parts = []
    for _ in range(7):
        m = int(SR * rng.uniform(0.02, 0.06))
        t = np.arange(m) / SR
        f = rng.uniform(200, 3000)
        sq = np.sign(np.sin(2 * np.pi * f * t))
        parts.append(np.round(sq * rng.uniform(0.3, 1) * 6) / 6)
        parts.append(np.zeros(int(SR * rng.uniform(0.0, 0.025))))
    x = np.concatenate(parts)
    return _stereo(x, pan=rng.uniform(-0.6, 0.6))


def shutter() -> np.ndarray:
    a, b = click(), click()
    gap = np.zeros((int(SR * 0.07), 2))
    return np.concatenate([a, gap, b * 0.8])


def cash() -> np.ndarray:
    """Caixa registradora ("ka-ching"): clique metalico + sino brilhante. Para dinheiro/preco."""
    n = int(SR * 1.1)
    t = np.arange(n) / SR
    k = np.zeros(n)
    m = int(SR * 0.05)
    k[:m] = _noise(m, 7) * np.exp(-np.arange(m) / SR * 120) * 0.7
    d = int(SR * 0.09)
    bell = sum(a * np.sin(2 * np.pi * f * t[: n - d]) * np.exp(-t[: n - d] * kk)
               for f, a, kk in ((2093, 1.0, 4.0), (3136, 0.6, 5.5), (4186, 0.35, 7.0), (6272, 0.15, 9.0)))
    k[d:] += bell * 0.8
    return _stereo(np.tanh(1.3 * k))


def tick() -> np.ndarray:
    """Relogio (4 tiques). Para tempo, prazo, rapidez."""
    parts = []
    for i in range(4):
        m = int(SR * 0.03)
        tt = np.arange(m) / SR
        f = 2600 if i % 2 == 0 else 2100
        parts.append(np.sin(2 * np.pi * f * tt) * np.exp(-tt * 180) + _noise(m, 8 + i) * np.exp(-tt * 300) * 0.3)
        parts.append(np.zeros(int(SR * 0.22)))
    return _stereo(np.concatenate(parts))


def alarm() -> np.ndarray:
    """Bipe duplo de alerta. Para urgencia ("ultimas vagas", "so hoje")."""
    parts = []
    for _ in range(2):
        m = int(SR * 0.13)
        tt = np.arange(m) / SR
        parts.append(np.sign(np.sin(2 * np.pi * 1250 * tt)) * 0.35 * _env(m, 0.02, 0.15))
        parts.append(np.zeros(int(SR * 0.07)))
    return _stereo(np.concatenate(parts))


def notify() -> np.ndarray:
    """Notificacao de celular (duas notas). Para app, celular, redes sociais, mensagem."""
    n1, n2 = int(SR * 0.11), int(SR * 0.35)
    t1, t2 = np.arange(n1) / SR, np.arange(n2) / SR
    a = np.sin(2 * np.pi * 1568 * t1) * np.exp(-t1 * 22)
    b = (np.sin(2 * np.pi * 2093 * t2) + 0.3 * np.sin(2 * np.pi * 4186 * t2)) * np.exp(-t2 * 9)
    return _stereo(np.concatenate([a, b]) * 0.8)


def sparkle() -> np.ndarray:
    """Brilho magico (arpejo agudo). Para solucao, segredo, bonus, presente."""
    out = np.zeros(int(SR * 1.0))
    for i, f in enumerate((2637, 3136, 3951, 4699, 5274)):
        st = int(SR * 0.06 * i)
        m = len(out) - st
        tt = np.arange(m) / SR
        out[st:] += np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6) * (0.9 - 0.12 * i)
    return _stereo(out, pan=np.linspace(-0.5, 0.5, len(out)))


def pen() -> np.ndarray:
    """Caneta riscando (traco rapido de marcador). Para riscar uma palavra / quebrar objecao."""
    d = 0.42
    n = int(SR * d)
    t = np.arange(n) / SR
    x = _noise(n, 7)
    x -= _lowpass_sweep(x, np.full(n, 1800.0))               # tira o grave: fica o "chiado" do papel
    x = _lowpass_sweep(x, np.full(n, 7000.0))
    stroke = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 9 * t))  # vai-e-volta do traco
    env = _env(n, 0.03, 0.35) * np.clip(1 - t / d, 0, 1) ** 0.5
    return _stereo(x * stroke * env, pan=np.linspace(-0.4, 0.4, n))


SOUNDS = {"whoosh": whoosh, "swipe": swipe, "pop": pop, "ding": ding, "boom": boom, "bass_drop": bass_drop,
          "riser": riser, "click": click, "glitch": glitch, "shutter": shutter,
          "cash": cash, "tick": tick, "alarm": alarm, "notify": notify, "sparkle": sparkle, "pen": pen}


def write_wav(path: Path, data: np.ndarray, peak_db: float = -3.0) -> None:
    peak = np.max(np.abs(data)) or 1.0
    data = data / peak * (10 ** (peak_db / 20))
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def ensure_sfx() -> None:
    SFX_DIR.mkdir(parents=True, exist_ok=True)
    for name, fn in SOUNDS.items():
        p = SFX_DIR / f"{name}.wav"
        if not p.exists():
            write_wav(p, fn())


def list_sfx() -> list[str]:
    return sorted(p.stem for p in SFX_DIR.iterdir() if p.suffix.lower() in EXTS) if SFX_DIR.exists() else []


def path(name: str) -> Path | None:
    for ext in (".wav", ".mp3", ".m4a", ".ogg"):
        p = SFX_DIR / f"{name}{ext}"
        if p.is_file():
            return p
    return None
