"""Transcricao com tempo por palavra: Parakeet (padrao) e faster-whisper (reserva e modelos escolhidos na tela).

Em maquinas com GPU AMD o CTranslate2 nao tem aceleracao, entao roda na CPU
com int8 (o Whisper "small" transcreve ~1 min de video em poucos segundos a
~1 min, dependendo do processador). Pode rodar sozinho:

    uv run python -m app.core.transcribe C:\\caminho\\video.mp4
"""
from __future__ import annotations

import json
import logging
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any, Callable

from . import ffmpeg, parakeet
from ..config import LANGUAGE, MODELS_DIR, SPEECH_MODEL, WHISPER_COMPUTE, WHISPER_DEVICE, WHISPER_MODEL, WHISPER_THREADS

log = logging.getLogger("clipforge.transcribe")
_models: dict[tuple[str, str, str], Any] = {}
_lock = threading.Lock()


def _device() -> tuple[str, str]:
    device = WHISPER_DEVICE
    if device == "auto":
        try:
            import ctranslate2

            device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
        except Exception:  # noqa: BLE001
            device = "cpu"
    compute = WHISPER_COMPUTE
    if compute == "auto":
        compute = "float16" if device == "cuda" else "int8"
    return device, compute


def prepare() -> None:
    """Baixa os modelos usados por padrao: o escolhido e o Whisper de reserva (instalador e nuvem)."""
    from faster_whisper import download_model

    download_model(WHISPER_MODEL, cache_dir=str(MODELS_DIR / "whisper"))
    if SPEECH_MODEL == parakeet.NAME:
        parakeet.load()


def load_model(size: str | None = None):
    from faster_whisper import WhisperModel

    size = size or WHISPER_MODEL
    device, compute = _device()
    key = (size, device, compute)
    with _lock:
        if key not in _models:
            try:
                _models[key] = WhisperModel(size, device=device, compute_type=compute,
                                            cpu_threads=WHISPER_THREADS,
                                            download_root=str(MODELS_DIR / "whisper"))
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    f"Nao consegui carregar o modelo Whisper '{size}'. Na primeira vez ele e baixado "
                    f"do Hugging Face (precisa de internet). Detalhe: {exc}") from exc
        return _models[key]


def transcribe(path: str | Path, model_size: str | None = None, language: str | None = None,
               initial_prompt: str | None = None,
               on_progress: Callable[[float], None] | None = None) -> dict[str, Any]:
    """Transcreve com o modelo pedido. O Parakeet passa a vez para o Whisper quando ha vocabulario
    (initial_prompt), quando o idioma nao e um dos dele ou quando ele falha (ex.: sem internet no 1o uso)."""
    requested = model_size or SPEECH_MODEL
    language = language or LANGUAGE
    if requested == parakeet.NAME:
        if not initial_prompt and language in parakeet.LANGUAGES:
            try:
                return _parakeet(Path(path), language, on_progress)
            except Exception:  # noqa: BLE001 - a reserva evita perder o video
                log.warning("Parakeet falhou; usando o Whisper %s", WHISPER_MODEL, exc_info=True)
        model_size = WHISPER_MODEL
    else:
        model_size = requested
    model = load_model(model_size)
    t0 = time.time()
    segments, info = model.transcribe(
        str(path),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 400},
        beam_size=5,
        initial_prompt=initial_prompt or None,
        condition_on_previous_text=False,
    )
    out: dict[str, Any] = {"language": info.language, "duration": info.duration,
                           "model": model_size, "requested": requested, "segments": []}
    for s in segments:
        words = [{"w": w.word.strip(), "s": round(w.start, 3), "e": round(w.end, 3),
                  "p": round(w.probability, 3)} for w in (s.words or []) if w.word.strip()]
        if not words:
            continue
        out["segments"].append({"s": round(s.start, 3), "e": round(s.end, 3),
                                "text": s.text.strip(), "words": words})
        if on_progress and info.duration:
            on_progress(min(0.999, s.end / info.duration))
    out["elapsed"] = round(time.time() - t0, 2)
    if on_progress:
        on_progress(1.0)
    return out


def _parakeet(path: Path, language: str, on_progress: Callable[[float], None] | None) -> dict[str, Any]:
    t0 = time.time()
    duration = ffmpeg.probe(path)["duration"]
    with tempfile.TemporaryDirectory(prefix="clipforge_") as tmp:
        wav = Path(tmp) / "fala.wav"            # o onnx-asr so le WAV; aqui pode chegar MP3 ou video
        ffmpeg.extract_audio(path, wav)
        segments = parakeet.transcribe(wav, duration, language, on_progress)
    if on_progress:
        on_progress(1.0)
    return {"language": language, "duration": duration, "model": parakeet.NAME, "requested": parakeet.NAME,
            "segments": segments, "elapsed": round(time.time() - t0, 2)}


def all_words(transcript: dict[str, Any]) -> list[dict[str, Any]]:
    return [w for seg in transcript.get("segments", []) for w in seg["words"]]


def words_in_range(transcript: dict[str, Any], start: float, end: float,
                   shift: bool = True) -> list[dict[str, Any]]:
    """Palavras dentro de [start, end], com tempos reindexados a partir de start."""
    res = []
    for w in all_words(transcript):
        if w["e"] <= start or w["s"] >= end:
            continue
        s, e = max(w["s"], start), min(w["e"], end)
        if shift:
            s, e = s - start, e - start
        res.append({**w, "s": round(s, 3), "e": round(e, 3)})
    return res


def remap_words(words: list[dict[str, Any]], keep: list[tuple[float, float]]) -> list[dict[str, Any]]:
    """Reposiciona palavras numa linha do tempo da qual trechos foram removidos."""
    res, offset = [], 0.0
    for a, b in keep:
        for w in words:
            if w["e"] <= a or w["s"] >= b:
                continue
            s, e = max(w["s"], a) - a + offset, min(w["e"], b) - a + offset
            if w["e"] - w["s"] <= 0.02:         # o Whisper da duracao zero a algumas palavras ("500"): nao podem sumir
                e = s + 0.05
            if e - s > 0.02:
                res.append({**w, "s": round(s, 3), "e": round(e, 3)})
        offset += b - a
    return res


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("uso: python -m app.core.transcribe <video> [modelo]")
        raise SystemExit(1)
    src = Path(sys.argv[1])
    result = transcribe(src, sys.argv[2] if len(sys.argv) > 2 else None,
                        on_progress=lambda p: print(f"\r{p * 100:5.1f}%", end="", flush=True))
    dst = src.with_suffix(".words.json")
    dst.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    n = sum(len(s["words"]) for s in result["segments"])
    print(f"\nOK: {len(result['segments'])} segmentos, {n} palavras em {result['elapsed']}s -> {dst}")
