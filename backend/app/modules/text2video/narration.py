"""Narracao do Texto para Video: uma fala por cena, com o tempo exato de cada palavra.

- edge-tts (gratis, vozes neurais PT-BR): o proprio servico devolve o tempo de cada palavra (WordBoundary),
  entao legendas, imagens e efeitos ficam sincronizados sem rodar o Whisper.
- Piper / voz clonada (locais): a cena e gerada inteira e os tempos das palavras sao distribuidos pelo tamanho
  de cada palavra dentro da duracao real do audio (a cena em si fica exata).
- Audio proprio enviado pelo usuario: transcrito pelo faster-whisper (tempo por palavra).

Cada cena vira um WAV em cache (nome = hash do texto + voz + velocidade + tom), entao editar uma cena
so refaz a fala dela.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import unicodedata
import wave
from pathlib import Path
from typing import Any, Callable

from ...core import ffmpeg
from ..voice import engines, studio
from ..voice.engines import VoiceError, split_ref

Progress = Callable[[float, str | None], None]
SR = 24000
CHARS_PER_SEC = 14.5          # ritmo medio de fala em PT-BR (edge e piper na velocidade 0)


def _n(w: str) -> str:
    t = unicodedata.normalize("NFKD", w.lower())
    return re.sub(r"[^\w%$]", "", "".join(c for c in t if not unicodedata.combining(c)))


def estimate_words(text: str, rate: int = 0, start: float = 0.0) -> list[dict[str, Any]]:
    """Tempo estimado de cada palavra (antes de existir audio). Usado para dividir o roteiro em cenas."""
    cps = CHARS_PER_SEC * max(0.5, 1 + rate / 100.0)
    t, out = start, []
    for tok in text.split():
        d = max(0.14, (len(tok) + 1) / cps)
        out.append({"w": tok, "s": round(t, 3), "e": round(t + d, 3)})
        t += d + (0.38 if tok[-1] in ".!?…" else 0.16 if tok[-1] in ",;:" else 0.0)
    return out


def align(tokens: list[str], spoken: list[dict[str, Any]], total: float) -> list[dict[str, Any]]:
    """Da o tempo de cada palavra do roteiro (com pontuacao) a partir das palavras que o motor falou.

    O motor pode juntar ou separar palavras ("R$ 10" -> "R$", "10"; numeros por extenso etc.): o que nao bate
    e interpolado pelos vizinhos, entao nenhuma palavra fica sem tempo.
    """
    sn = [_n(w["w"]) for w in spoken]
    times: list[tuple[float, float] | None] = [None] * len(tokens)
    j = 0
    for i, tok in enumerate(tokens):
        n = _n(tok)
        if not n:
            continue
        hit = None
        for k in range(j, min(len(spoken), j + 4)):
            a = sn[k]
            if a and (a == n or (len(a) >= 2 and n.startswith(a)) or (len(n) >= 3 and a.startswith(n))):
                hit = k
                break
        if hit is None:
            continue
        m, acc = hit, sn[hit]
        while m + 1 < len(spoken) and len(acc) < len(n) and n.startswith(acc + sn[m + 1]):
            m += 1
            acc += sn[m]
        times[i] = (float(spoken[hit]["s"]), float(spoken[m]["e"]))
        j = m + 1
    # interpola os buracos pelo tamanho das palavras
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        if times[i] is not None:
            s, e = times[i]  # type: ignore[misc]
            out.append({"w": tokens[i], "s": round(s, 3), "e": round(max(e, s + 0.05), 3)})
            i += 1
            continue
        k = i
        while k < len(tokens) and times[k] is None:
            k += 1
        a = out[-1]["e"] if out else 0.0
        b = times[k][0] if k < len(tokens) else max(a + 0.2 * (k - i), total)  # type: ignore[index]
        chars = [len(t) + 1 for t in tokens[i:k]]
        tot = sum(chars) or 1
        t = a
        for idx, c in zip(range(i, k), chars):
            d = (b - a) * c / tot
            out.append({"w": tokens[idx], "s": round(t, 3), "e": round(t + d, 3)})
            t += d
        i = k
    return out


def scale_words(tokens: list[str], duration: float, lead: float = 0.04) -> list[dict[str, Any]]:
    """Motores sem tempo por palavra: distribui pela duracao real (pausas maiores depois de pontuacao)."""
    est = estimate_words(" ".join(tokens))
    if not est:
        return []
    k = max(0.05, duration - lead * 2) / max(0.05, est[-1]["e"])
    return [{"w": w["w"], "s": round(lead + w["s"] * k, 3), "e": round(lead + w["e"] * k, 3)} for w in est]


# ------------------------------------------------------------------ edge-tts com WordBoundary

async def _edge_stream(text: str, voice: str, rate: int, pitch_st: float, mp3: Path) -> list[dict[str, Any]]:
    import edge_tts

    comm = edge_tts.Communicate(text, voice, rate=f"{int(rate):+d}%", pitch=f"{int(round(pitch_st * 8)):+d}Hz",
                                boundary="WordBoundary")
    words: list[dict[str, Any]] = []
    with open(mp3, "wb") as f:
        async for ch in comm.stream():
            if ch["type"] == "audio":
                f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                s = ch["offset"] / 1e7
                words.append({"w": ch["text"], "s": s, "e": s + ch["duration"] / 1e7})
    return words


def edge_words(text: str, voice: str, out_wav: Path, rate: int = 0, pitch_st: float = 0.0) -> list[dict[str, Any]]:
    """Gera o WAV com edge-tts e devolve as palavras faladas com tempo (s)."""
    try:
        import edge_tts  # noqa: F401
    except ImportError as e:
        raise VoiceError("Pacote edge-tts não instalado (rode scripts\\instalar.bat de novo)") from e
    voice = voice if voice in engines.EDGE_VOICES else "pt-BR-FranciscaNeural"
    mp3 = out_wav.with_suffix(".edge.mp3")
    try:
        words = asyncio.run(_edge_stream(text, voice, rate, pitch_st, mp3))
    except Exception as e:  # noqa: BLE001 - rede/servico
        mp3.unlink(missing_ok=True)
        raise VoiceError(f"A voz online (Edge) precisa de internet e não respondeu: {e}. "
                         "Use uma voz local (Piper) para trabalhar offline.") from e
    if not mp3.exists() or mp3.stat().st_size < 500:
        raise VoiceError("O serviço de voz online não devolveu áudio")
    ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", mp3, "-ac", "1", "-ar", str(SR),
                                 "-c:a", "pcm_s16le", out_wav))
    mp3.unlink(missing_ok=True)
    return words


def wav_seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def trim_silence(path: Path, text: str, floor_db: float = -45.0) -> float:
    """As vozes deixam ate 1 s mudo no fim de cada trecho, e o video ficava com um buraco entre as cenas.
    Sobra um respiro curto depois de frase completa e quase nada no meio dela. Devolve os segundos cortados do comeco."""
    import numpy as np

    with wave.open(str(path), "rb") as w:
        params, pcm = w.getparams(), np.frombuffer(w.readframes(w.getnframes()), np.int16)
    if params.nchannels != 1:
        return 0.0
    n = params.framerate // 100
    frames = pcm[: len(pcm) // n * n].reshape(-1, n).astype(np.float32) / 32768
    loud = np.flatnonzero(np.sqrt((frames ** 2).mean(axis=1)) > 10 ** (floor_db / 20))
    if not len(loud):
        return 0.0
    tail = 0.24 if text.rstrip()[-1:] in ".!?…" else 0.04
    a = max(0, int(loud[0]) * n - int(0.05 * params.framerate))
    b = min(len(pcm), (int(loud[-1]) + 1) * n + int(tail * params.framerate))
    with wave.open(str(path), "wb") as w:
        w.setparams(params)
        w.writeframes(pcm[a:b].tobytes())
    return a / params.framerate


def scene_key(text: str, voice: str, rate: int, pitch: float) -> str:
    return hashlib.sha1(f"{voice}|{int(rate)}|{float(pitch):.2f}|{text.strip()}|2".encode()).hexdigest()[:16]


def speak_scene(text: str, voice: str, cache_dir: Path, owner: str = "local", rate: int = 0, pitch: float = 0.0,
                progress: Progress | None = None) -> dict[str, Any]:
    """Uma cena -> {file, seconds, words (relativas ao inicio da cena), key, engine}. Usa cache."""
    text = re.sub(r"\s+", " ", text or "").strip()
    if not text:
        raise VoiceError("Cena sem texto para narrar")
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = scene_key(text, voice, rate, pitch)
    wav, meta = cache_dir / f"{key}.wav", cache_dir / f"{key}.json"
    if wav.is_file() and meta.is_file():
        return json.loads(meta.read_text(encoding="utf-8"))
    engine, vid = split_ref(voice)
    tokens = text.split()
    if engine == "edge":
        raw = cache_dir / f"{key}.raw.wav"
        spoken = edge_words(text, vid, raw, rate, pitch)
        # mesmo acabamento dos outros motores (pcm 24 kHz mono)
        ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", raw, "-ac", "1", "-ar", str(SR),
                                     "-c:a", "pcm_s16le", wav))
        raw.unlink(missing_ok=True)
        cut = trim_silence(wav, text)
        secs = wav_seconds(wav)
        words = align(tokens, [{**w, "s": max(0.0, w["s"] - cut), "e": max(0.0, w["e"] - cut)} for w in spoken], secs)
    else:
        studio.speak(text, voice, wav, owner, rate, pitch, progress=progress or (lambda *_: None))
        trim_silence(wav, text)
        secs = wav_seconds(wav)
        words = scale_words(tokens, secs)
    info = {"file": wav.name, "seconds": round(secs, 3), "words": words, "key": key, "engine": engine,
            "voice": f"{engine}:{vid}"}
    meta.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info


def join_wavs(parts: list[tuple[Path | None, float]], out: Path) -> float:
    """[(wav ou None=silencio, segundos)] -> um WAV unico 24 kHz mono. Devolve a duracao."""
    pcm = bytearray()
    for path, secs in parts:
        if path is None:
            pcm += b"\x00\x00" * int(SR * max(0.0, secs))
            continue
        with wave.open(str(path), "rb") as w:
            if w.getframerate() != SR or w.getnchannels() != 1:
                raise VoiceError("Trecho de narração em formato inesperado")
            pcm += w.readframes(w.getnframes())
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(pcm))
    return len(pcm) / 2 / SR
