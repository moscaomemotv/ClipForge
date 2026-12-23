"""Transcricao com o Parakeet TDT 0.6b v3 (NVIDIA, CC-BY-4.0) pelo onnx-asr, na CPU.

Em portugues ele e mais rapido e erra menos que o Whisper small na CPU (caso das GPUs AMD). Nao aceita
vocabulario (initial_prompt); nesse caso, e em idiomas fora da lista, quem transcreve e o Whisper.
"""
from __future__ import annotations

import gc
import math
import threading
from pathlib import Path
from typing import Any, Callable

from ..config import MODELS_DIR, WHISPER_THREADS
from . import numeros

NAME = "parakeet"
LANGUAGES = {"bg", "cs", "da", "de", "el", "en", "es", "et", "fi", "fr", "hr", "hu", "it", "lt", "lv", "mt", "nl",
             "pl", "pt", "ro", "ru", "sk", "sl", "sv", "uk"}
# versoes fixas: o que foi testado e o que baixa
ASR = ("istupakov/parakeet-tdt-0.6b-v3-onnx", "2b137ccbd5ba5421c1e1391a227af0ab94a9beb5",
       ["config.json", "vocab.txt", "encoder-model.int8.onnx", "decoder_joint-model.int8.onnx"])
VAD = ("istupakov/silero-vad-onnx", "4eb445749f1adca3812a6a971e870c7d344d733d", None)
MAX_TAIL = 0.4     # s; duracao maxima do ultimo pedaco de uma palavra antes de uma pausa

_model: Any = None
_lock = threading.Lock()


def _download(repo: tuple[str, str, list[str] | None]) -> str:
    from huggingface_hub import snapshot_download

    name, revision, files = repo
    kw = {"revision": revision, "allow_patterns": files, "cache_dir": str(MODELS_DIR / "parakeet")}
    try:
        return snapshot_download(name, local_files_only=True, **kw)   # ja baixado: funciona sem internet
    except Exception:  # noqa: BLE001
        return snapshot_download(name, **kw)


def load() -> Any:
    global _model
    with _lock:
        if _model is None:
            import onnx_asr
            import onnxruntime as rt

            opts = rt.SessionOptions()
            opts.intra_op_num_threads = WHISPER_THREADS
            # sem VNNI (Ryzen 1000 a 5000, Intel mais antigos) a conta int8 rapida do onnxruntime estoura e o texto
            # sai sem sentido, sem erro nenhum. A conta exata custa ~40% a mais onde ha VNNI, mas vale em qualquer PC.
            opts.add_session_config_entry("session.x64quantprecision", "1")
            common = {"sess_options": opts, "providers": ["CPUExecutionProvider"]}
            asr = onnx_asr.load_model("nemo-parakeet-tdt-0.6b-v3", _download(ASR), quantization="int8", **common)
            vad = onnx_asr.load_vad("silero", _download(VAD), providers=["CPUExecutionProvider"])
            _model = asr.with_vad(vad, min_silence_duration_ms=400, speech_pad_ms=200).with_timestamps()
        return _model


def unload() -> None:
    """Libera memoria para a IA local (roteiro e figuras). O modelo volta no proximo uso."""
    global _model
    with _lock:
        _model = None
    gc.collect()


def words_from_tokens(tokens: list[str], times: list[float], logprobs: list[float] | None,
                      start: float, end: float) -> list[dict[str, Any]]:
    """Junta os pedacos (" pres", "en", "ça", ",") em palavras. O modelo so da o COMECO de cada pedaco."""
    words: list[dict[str, Any]] = []
    space = True
    for i, tok in enumerate(tokens):
        text = tok.strip(" ▁")
        space = space or tok[:1] in (" ", "▁")
        if not text:                        # o espaco as vezes vem sozinho: " " + "ônibus", " " + "10"
            continue
        t = start + times[i]
        lp = logprobs[i] if logprobs else 0.0
        if space:
            words.append({"w": text, "s": t, "last": t, "stop": None, "lp": [lp]})
        else:
            w = words[-1]
            w["w"] += text
            if any(c.isalnum() for c in text):
                w["last"], w["stop"] = t, None
                w["lp"].append(lp)
            elif w["stop"] is None:
                w["stop"] = t               # a pontuacao marca onde a palavra acabou
        space = tok[-1:] in (" ", "▁")
    out = []
    for i, w in enumerate(words):
        limit = words[i + 1]["s"] if i + 1 < len(words) else max(end, w["last"] + 0.08)
        stop = min(limit, w["stop"] or limit, w["last"] + MAX_TAIL)
        out.append({"w": w["w"], "s": round(w["s"], 3), "e": round(max(stop, w["s"] + 0.04), 3),
                    "p": round(math.exp(sum(w["lp"]) / len(w["lp"])), 3)})
    return [w for w in out if any(c.isalnum() or c in "%$" for c in w["w"])]


def sentences(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    out: list[list[dict[str, Any]]] = [[]]
    for w in words:
        out[-1].append(w)
        if w["w"][-1] in ".!?…":
            out.append([])
    return [s for s in out if s]


def transcribe(wav: Path, duration: float, language: str,
               on_progress: Callable[[float], None] | None = None) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    for r in load().recognize(str(wav)):
        words = words_from_tokens(r.tokens or [], r.timestamps or [], r.logprobs, r.start, r.end)
        if language == "pt":
            words = numeros.digits(words)
        for s in sentences(words):
            segments.append({"s": s[0]["s"], "e": s[-1]["e"], "text": " ".join(w["w"] for w in s), "words": s})
        if on_progress and duration:
            on_progress(min(0.999, r.end / duration))
    return segments
