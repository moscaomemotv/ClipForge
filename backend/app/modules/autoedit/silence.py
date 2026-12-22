"""Remocao de silencios: detecta fala por energia (+ palavras do Whisper) e
monta a lista de trechos mantidos, alinhada a grade de frames."""
from __future__ import annotations

import math
import re
import unicodedata
import wave
from pathlib import Path
from typing import Any

import numpy as np

FILLERS = {"hum", "hmm", "hm", "ahn", "aham", "ah", "eh", "uh", "uhm", "ãh", "éé", "ééé", "é...", "hã"}
KEEP_TWICE = {"não", "sim", "bem", "oi", "vai", "já", "só", "ha", "um"}      # repetir aqui e enfase, nao gaguejo


def mark_fillers(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Marca hesitacoes: "hum", "ah" e a primeira parte de um gaguejo ("é, é...", "eu eu", "que que")."""
    out = [{**w, "filler": _norm(w["w"]) in FILLERS} for w in words]
    for a, b in zip(out, out[1:]):
        t = _norm(a["w"])
        if t and t == _norm(b["w"]) and len(t) <= 3 and b["s"] - a["e"] < 0.8 and not t.isdigit() and t not in KEEP_TWICE:
            a["filler"] = True
    return out


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    return data.reshape(-1, ch), sr


def write_wav(path: Path, data: np.ndarray, sr: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(data.shape[1])
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.ascontiguousarray(data, dtype=np.int16).tobytes())


def speech_mask(data: np.ndarray, sr: int, frame: float = 0.02,
                threshold_db: float | str = "auto") -> tuple[np.ndarray, float, float]:
    mono = data.astype(np.float32).mean(axis=1) / 32768.0
    n = int(sr * frame)
    frames = len(mono) // n
    if frames == 0:
        return np.zeros(0, bool), frame, -40.0
    rms = np.sqrt((mono[: frames * n].reshape(frames, n) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    if threshold_db == "auto" or threshold_db is None:
        floor = np.percentile(db, 10)
        speech = np.percentile(db, 90)
        thr = float(np.clip(floor + 0.35 * (speech - floor), -50, -26))
    else:
        thr = float(threshold_db)
    return db > thr, frame, thr


def keep_segments(mask: np.ndarray, frame: float, duration: float, words: list[dict[str, Any]] | None,
                  min_silence: float = 0.45, padding: float = 0.12, min_keep: float = 0.25,
                  remove_fillers: bool = False) -> list[tuple[float, float]]:
    speech = mask.copy()
    if words and remove_fillers:
        words = mark_fillers(words)
    if words:  # nunca corta no meio de uma palavra reconhecida
        for w in words:
            if remove_fillers and w.get("filler"):
                continue
            a, b = int(w["s"] / frame), int(math.ceil(w["e"] / frame))
            speech[max(0, a):min(len(speech), b)] = True
        if remove_fillers:
            for w in words:
                if w.get("filler"):
                    a, b = int(w["s"] / frame), int(math.ceil(w["e"] / frame))
                    speech[max(0, a):min(len(speech), b)] = False
    segs: list[list[float]] = []
    start = None
    for i, v in enumerate(speech):
        if v and start is None:
            start = i
        elif not v and start is not None:
            segs.append([start * frame, i * frame])
            start = None
    if start is not None:
        segs.append([start * frame, len(speech) * frame])
    # junta trechos separados por pausas curtas
    merged: list[list[float]] = []
    for s in segs:
        if merged and s[0] - merged[-1][1] < min_silence:
            merged[-1][1] = s[1]
        else:
            merged.append(s)
    out = []
    for a, b in merged:
        a, b = max(0.0, a - padding), min(duration, b + padding)
        if b - a < min_keep:
            continue
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return out or [(0.0, duration)]


def snap(segments: list[tuple[float, float]], fps: float, duration: float) -> list[tuple[float, float]]:
    res = []
    for a, b in segments:
        fa, fb = round(a * fps), round(min(b, duration) * fps)
        if fb - fa >= 2:
            res.append((fa / fps, fb / fps))
    return res


def cut_audio(src_wav: Path, dst_wav: Path, segments: list[tuple[float, float]], fade: float = 0.012) -> float:
    data, sr = read_wav(src_wav)
    parts = []
    nf = int(sr * fade)
    ramp = np.linspace(0.0, 1.0, nf, dtype=np.float32)[:, None] if nf > 1 else None
    for a, b in segments:
        x = data[int(round(a * sr)):int(round(b * sr))].astype(np.float32)
        if ramp is not None and len(x) > 2 * nf:
            x[:nf] *= ramp
            x[-nf:] *= ramp[::-1]
        parts.append(x)
    out = np.concatenate(parts) if parts else np.zeros((1, data.shape[1]), np.float32)
    write_wav(dst_wav, np.clip(out, -32768, 32767).astype(np.int16), sr)
    return len(out) / sr


def select_expr(segments: list[tuple[float, float]], fps: float) -> str:
    half = 0.5 / fps
    return "+".join(f"between(t,{a - half:.4f},{b - half:.4f})" for a, b in segments)


def _norm(t: str) -> str:
    t = re.sub(r"[^\w.]+", "", t.lower())
    return unicodedata.normalize("NFC", t)
