"""Deteccao de momentos virais por heuristica local (sem API paga).

Cada janela candidata (15-90 s, comecando e terminando em fim de frase) ganha
uma nota 0-100 combinando: gancho nos primeiros segundos, palavras de impacto,
energia do audio, ritmo de fala, ideia completa e duracao.
"""
from __future__ import annotations

import re
import unicodedata
import wave
from pathlib import Path
from typing import Any

import numpy as np

from ...core.transcribe import all_words


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


HOOK_PHRASES = [
    "voce sabia", "ninguem te conta", "ninguem fala", "o segredo", "a verdade", "o maior erro",
    "pare de", "nunca", "jamais", "presta atencao", "olha so", "imagina", "o problema",
    "por que", "porque voce", "como eu", "como voce", "o que acontece", "deixa eu te contar",
    "a real", "sabe qual", "sabe o que", "isso mudou", "mudou minha vida", "vou te mostrar",
    "o motivo", "simples", "ninguem acredita", "chocante", "absurdo", "inacreditavel", "cuidado",
    "atencao", "dica", "erro", "segredo", "melhor", "pior", "primeiro", "ultimo", "rico", "dinheiro",
]
IMPACT_WORDS = {
    "incrivel", "absurdo", "loucura", "louco", "impressionante", "insano", "bizarro", "surreal",
    "nunca", "sempre", "todo", "todos", "ninguem", "milhao", "milhoes", "mil", "dinheiro", "rico",
    "pobre", "vida", "morte", "medo", "amor", "odio", "verdade", "mentira", "segredo", "erro",
    "sucesso", "fracasso", "problema", "solucao", "importante", "serio", "real", "exatamente",
    "caramba", "nossa", "gente", "mano", "cara", "kkk", "haha", "rs", "socorro", "pqp",
}
_HOOKS = [_norm(h) for h in HOOK_PHRASES]
_NUM = re.compile(r"\d")


def audio_energy(wav_path: Path, hop: float = 0.5) -> tuple[np.ndarray, float]:
    """RMS por janela de `hop` segundos (normalizado pela mediana)."""
    with wave.open(str(wav_path), "rb") as w:
        sr = w.getframerate()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)
        if w.getnchannels() > 1:
            data = data.reshape(-1, w.getnchannels()).mean(axis=1)
    n = int(sr * hop)
    frames = len(data) // n
    if frames == 0:
        return np.ones(1), hop
    rms = np.sqrt((data[: frames * n].reshape(frames, n) ** 2).mean(axis=1) + 1e-9)
    med = np.median(rms[rms > np.percentile(rms, 10)]) if frames > 4 else rms.mean()
    return rms / (med + 1e-9), hop


def sentences(transcript: dict[str, Any], max_gap: float = 0.9) -> list[dict[str, Any]]:
    out, cur = [], []
    for w in all_words(transcript):
        if cur and (w["s"] - cur[-1]["e"] > max_gap):
            out.append(cur)
            cur = []
        cur.append(w)
        if re.search(r"[.!?…]$", w["w"]):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return [{"s": ws[0]["s"], "e": ws[-1]["e"], "words": ws,
             "text": " ".join(x["w"] for x in ws)} for ws in out]


def _score(window: list[dict[str, Any]], energy: np.ndarray, hop: float, target: float) -> dict[str, Any]:
    words = [w for s in window for w in s["words"]]
    s, e = window[0]["s"], window[-1]["e"]
    dur = e - s
    text = " ".join(x["text"] for x in window)
    ntext = _norm(text)
    hook_words = [w for w in words if w["s"] < s + 3.5]
    hook_text = _norm(" ".join(w["w"] for w in hook_words))

    hook = 0.0
    hook += 0.5 * min(2, sum(1 for h in _HOOKS if h in hook_text))
    hook += 0.4 if "?" in " ".join(w["w"] for w in hook_words) else 0
    hook += 0.3 if _NUM.search(hook_text) else 0
    hook += 0.2 if re.search(r"\bvoce\b|\bvc\b|\bteu\b|\bsua?\b", hook_text) else 0
    hook = min(1.0, hook)

    tokens = re.findall(r"\w+", ntext)
    impact = min(1.0, 8 * sum(1 for t in tokens if t in IMPACT_WORDS) / max(1, len(tokens)))
    impact = min(1.0, impact + 0.15 * sum(1 for h in _HOOKS if h in ntext) / 3)
    questions = min(1.0, text.count("?") / 3)
    exclam = min(1.0, text.count("!") / 3)

    a, b = int(s / hop), max(int(s / hop) + 1, int(e / hop))
    seg = energy[a:b] if a < len(energy) else np.ones(1)
    en = float(np.clip((np.mean(seg) - 0.8) / 0.8, 0, 1)) if seg.size else 0.5
    peaks = float(np.clip((np.percentile(seg, 90) - 1.2) / 1.2, 0, 1)) if seg.size else 0.0

    wps = len(words) / max(1.0, dur)
    pace = float(np.clip(1 - abs(wps - 3.0) / 2.0, 0, 1))
    complete = 1.0 if re.search(r"[.!?…]$", window[-1]["words"][-1]["w"]) else 0.4
    dur_fit = float(np.clip(1 - abs(dur - target) / target, 0, 1))
    conf = float(np.mean([w.get("p", 0.8) for w in words])) if words else 0.5

    score = (30 * hook + 18 * impact + 6 * questions + 4 * exclam + 12 * en + 6 * peaks
             + 10 * pace + 6 * complete + 5 * dur_fit + 3 * conf)
    title = next((x["text"] for x in window if len(x["text"]) > 12), window[0]["text"])
    return {"start": round(max(0.0, s - 0.15), 2), "end": round(e + 0.35, 2), "duration": round(dur, 2),
            "score": round(min(100.0, score), 1), "title": title[:90], "text": text,
            "features": {"hook": round(hook, 2), "impact": round(impact, 2), "energy": round(en, 2),
                         "pace": round(pace, 2), "complete": complete}}


def find_highlights(transcript: dict[str, Any], energy: np.ndarray, hop: float, n_clips: int = 5,
                    min_dur: float = 20, max_dur: float = 60) -> list[dict[str, Any]]:
    sents = sentences(transcript)
    if not sents:
        return []
    target = (min_dur + max_dur) / 2
    cands = []
    for i in range(len(sents)):
        for j in range(i, len(sents)):
            dur = sents[j]["e"] - sents[i]["s"]
            if dur > max_dur:
                break
            if dur >= min_dur:
                cands.append(_score(sents[i:j + 1], energy, hop, target))
    if not cands:  # video curto: usa o video todo como um corte
        cands = [_score(sents, energy, hop, target)]
    cands.sort(key=lambda c: c["score"], reverse=True)
    chosen: list[dict[str, Any]] = []
    for c in cands:
        if all(c["end"] <= o["start"] or c["start"] >= o["end"] for o in chosen):
            chosen.append(c)
        if len(chosen) >= n_clips:
            break
    return chosen
