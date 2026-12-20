"""Trilha de fundo do tutorial, sintetizada (sem direitos autorais): pad + baixo + batida leve, 100 BPM."""
import sys
import wave

import numpy as np

SR, BPM, DUR = 48000, 100, float(sys.argv[2]) if len(sys.argv) > 2 else 120.0
beat = 60 / BPM
n = int(SR * DUR)
t = np.arange(n) / SR
out = np.zeros((n, 2))
# Am - F - C - G, 2 compassos cada acorde
chords = [(57, 60, 64), (53, 57, 60), (48, 52, 55), (55, 59, 62)]
hz = lambda m: 440 * 2 ** ((m - 69) / 12)
bar = beat * 4
for i in range(int(DUR / (bar * 2)) + 1):
    start = i * bar * 2
    c = chords[i % 4]
    a, b = int(start * SR), min(n, int((start + bar * 2) * SR))
    if a >= n:
        break
    tt = t[a:b] - start
    env = np.clip(tt / 0.6, 0, 1) * np.clip((bar * 2 - tt) / 0.6, 0, 1)
    pad = sum(np.sin(2 * np.pi * hz(m + 12) * tt + np.sin(2 * np.pi * 0.3 * tt) * 0.4) for m in c) / 3
    pad += sum(np.sin(2 * np.pi * hz(m + 12) * 1.004 * tt) for m in c) / 6
    bass = np.sin(2 * np.pi * hz(c[0] - 12) * tt) * 0.6
    out[a:b, 0] += (pad * 0.9 + bass) * env
    out[a:b, 1] += (pad * 1.0 + bass) * env
# batida: kick nos tempos 1 e 3, chimbal nos contratempos
rng = np.random.default_rng(7)
for k in range(int(DUR / beat)):
    s = int(k * beat * SR)
    if k % 2 == 0:
        m = min(int(0.25 * SR), n - s)
        tk = np.arange(m) / SR
        kick = np.sin(2 * np.pi * np.cumsum(50 + 90 * np.exp(-tk * 30)) / SR) * np.exp(-tk * 9)
        out[s:s + m] += kick[:, None] * 0.9
    h = int((k + 0.5) * beat * SR)
    m = min(int(0.05 * SR), n - h)
    if m > 0:
        hat = rng.standard_normal(m) * np.exp(-np.arange(m) / SR * 90)
        hat = np.diff(hat, prepend=0)
        out[h:h + m] += hat[:, None] * 0.12
fade = np.clip(np.minimum(t / 2, (DUR - t) / 3), 0, 1)
out *= fade[:, None]
out /= np.max(np.abs(out)) / 0.7
with wave.open(sys.argv[1], 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((out * 32767).astype('<i2').tobytes())
