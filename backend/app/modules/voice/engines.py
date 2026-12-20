"""Motores de voz. Todos devolvem um WAV mono; o acabamento (velocidade/tom/volume/metadados) e no studio.

- piper : local e offline (Piper, ONNX na CPU). Cada voz baixa uma vez (~60 MB) para models/piper.
- edge  : vozes neurais da Microsoft pelo edge-tts. Gratis, sem chave, mas precisa de internet.
- clone : a voz do proprio usuario, local, pelo motor opcional engines/clone (ver clone_runner.py).
"""
from __future__ import annotations

import logging
import shutil
import urllib.request
import wave
from pathlib import Path
from typing import Any, Callable

from ... import config
from ...core import ffmpeg

log = logging.getLogger("clipforge.voice")
Progress = Callable[[float, str | None], None]

PIPER_DIR = config.MODELS_DIR / "piper"
PIPER_URL = ("https://huggingface.co/rhasspy/piper-voices/resolve/main/"
             "{fam}/{code}/{name}/{q}/{code}-{name}-{q}{ext}?download=true")

# Catalogo exibido na interface. "id" e o que vai salvo nos projetos (ex.: "piper:pt_BR-faber-medium").
PIPER_VOICES: dict[str, dict[str, str]] = {
    "pt_BR-faber-medium": {"label": "Faber", "gender": "masculina", "desc": "Grave e calmo, bom para narração"},
    "pt_BR-cadu-medium": {"label": "Cadu", "gender": "masculina", "desc": "Jovem e direto"},
    "pt_BR-jeff-medium": {"label": "Jeff", "gender": "masculina", "desc": "Neutro, estilo locutor"},
    "pt_BR-edresson-low": {"label": "Edresson", "gender": "masculina", "desc": "Leve e rápido (qualidade menor)"},
}
EDGE_VOICES: dict[str, dict[str, str]] = {
    "pt-BR-FranciscaNeural": {"label": "Francisca", "gender": "feminina", "desc": "Clara e simpática"},
    "pt-BR-ThalitaMultilingualNeural": {"label": "Thalita", "gender": "feminina", "desc": "Expressiva, natural"},
    "pt-BR-AntonioNeural": {"label": "Antônio", "gender": "masculina", "desc": "Firme, estilo jornal"},
    "pt-BR-MacerioMultilingualNeural": {"label": "Macério", "gender": "masculina", "desc": "Expressivo, natural"},
}
DEFAULT_VOICE = "piper:pt_BR-faber-medium"


class VoiceError(RuntimeError):
    pass


def split_ref(ref: str) -> tuple[str, str]:
    """"piper:pt_BR-faber-medium" -> ("piper", "pt_BR-faber-medium"). Ids antigos do Edge sem prefixo continuam valendo."""
    ref = (ref or "").strip()
    if ":" in ref:
        eng, _, vid = ref.partition(":")
        return eng, vid
    if ref in EDGE_VOICES:
        return "edge", ref
    return split_ref(DEFAULT_VOICE)


# ------------------------------------------------------------------ Piper (local)

def piper_paths(name: str) -> tuple[Path, Path]:
    return PIPER_DIR / f"{name}.onnx", PIPER_DIR / f"{name}.onnx.json"


def piper_downloaded(name: str) -> bool:
    m, c = piper_paths(name)
    return m.is_file() and c.is_file()


def piper_download(name: str, progress: Progress | None = None) -> None:
    if name not in PIPER_VOICES:
        raise VoiceError(f"Voz Piper desconhecida: {name}")
    if piper_downloaded(name):
        return
    code, vname, q = name.split("-", 2)
    fam = code.split("_")[0]
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    for ext in (".onnx.json", ".onnx"):
        dst = PIPER_DIR / f"{name}{ext}"
        url = PIPER_URL.format(fam=fam, code=code, name=vname, q=q, ext=ext)
        tmp = dst.with_suffix(dst.suffix + ".part")
        try:
            with urllib.request.urlopen(url, timeout=60) as r, open(tmp, "wb") as f:  # noqa: S310 - URL fixa
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while chunk := r.read(1 << 16):
                    f.write(chunk)
                    done += len(chunk)
                    if progress and total and ext == ".onnx":
                        progress(done / total, f"Baixando a voz {PIPER_VOICES[name]['label']} "
                                               f"({done >> 20}/{total >> 20} MB, só na 1ª vez)...")
            tmp.replace(dst)
        except Exception as e:  # noqa: BLE001
            tmp.unlink(missing_ok=True)
            raise VoiceError(f"Não consegui baixar a voz {name} (precisa de internet só na 1ª vez): {e}") from e


_piper_cache: dict[str, Any] = {}


def _piper_voice(name: str):
    if name not in _piper_cache:
        try:
            from piper_tts import PiperVoice  # piper-tts >= 1.4
        except ImportError:
            try:
                from piper import PiperVoice
            except ImportError as e:
                raise VoiceError("Pacote piper-tts não instalado (rode scripts\\instalar.bat de novo)") from e
        m, c = piper_paths(name)
        _piper_cache.clear()  # uma voz carregada por vez (~100 MB de RAM cada)
        _piper_cache[name] = PiperVoice.load(m, config_path=c)
    return _piper_cache[name]


def synth_piper(text: str, name: str, out_wav: Path, rate: int = 0, progress: Progress | None = None) -> Path:
    if name not in PIPER_VOICES:
        name = split_ref(DEFAULT_VOICE)[1]
    piper_download(name, progress)
    try:
        from piper_tts import SynthesisConfig
    except ImportError:
        from piper import SynthesisConfig
    voice = _piper_voice(name)
    # length_scale > 1 = mais devagar. rate em % (+20 = 20% mais rapido)
    cfg = SynthesisConfig(length_scale=1.0 / max(0.5, 1 + rate / 100.0), sentence_silence=0.25)
    with wave.open(str(out_wav), "wb") as w:
        voice.synthesize_wav(text, w, syn_config=cfg)
    return out_wav


# ------------------------------------------------------------------ Edge (online)

def synth_edge(text: str, name: str, out_wav: Path, rate: int = 0, pitch_st: float = 0) -> Path:
    try:
        import edge_tts
    except ImportError as e:
        raise VoiceError("Pacote edge-tts não instalado (rode scripts\\instalar.bat de novo)") from e
    name = name if name in EDGE_VOICES else "pt-BR-FranciscaNeural"
    mp3 = out_wav.with_suffix(".edge.mp3")
    try:
        # ~8 Hz por semitom na faixa da voz falada (aproximacao boa o bastante para ajuste fino)
        edge_tts.Communicate(text, name, rate=f"{int(rate):+d}%", pitch=f"{int(round(pitch_st * 8)):+d}Hz").save_sync(str(mp3))
    except Exception as e:  # noqa: BLE001 - rede/servico
        raise VoiceError(f"A voz online (Edge) precisa de internet e não respondeu: {e}. "
                         "Use uma voz local (Piper) para trabalhar offline.") from e
    if not mp3.exists() or mp3.stat().st_size < 1000:
        raise VoiceError("O serviço de voz online não devolveu áudio")
    ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", mp3, "-ac", "1", "-ar", "24000", out_wav))
    mp3.unlink(missing_ok=True)
    return out_wav


def catalog() -> list[dict[str, Any]]:
    items = [{"id": f"piper:{k}", "engine": "piper", "offline": True, "downloaded": piper_downloaded(k), **v}
             for k, v in PIPER_VOICES.items()]
    items += [{"id": f"edge:{k}", "engine": "edge", "offline": False, "downloaded": True, **v}
              for k, v in EDGE_VOICES.items()]
    return items


def uv_path() -> str | None:
    found = shutil.which("uv")
    if found:
        return found
    for p in (Path.home() / ".local" / "bin" / "uv.exe", Path.home() / ".local" / "bin" / "uv",
              Path.home() / ".cargo" / "bin" / "uv.exe"):
        if p.is_file():
            return str(p)
    return None
