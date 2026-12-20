"""Narracao com voz de IA (gratis, sem chave): Microsoft Edge TTS via pacote edge-tts.

Precisa de internet so na hora de gerar o audio (o texto vai para o servico de voz do Edge).
Se nao houver internet, o job continua sem narracao e avisa.
"""
from __future__ import annotations

from pathlib import Path

VOICES = {
    "pt-BR-AntonioNeural": "Antônio (masculina)",
    "pt-BR-FranciscaNeural": "Francisca (feminina)",
    "pt-BR-ThalitaMultilingualNeural": "Thalita (feminina, expressiva)",
    "pt-BR-MacerioMultilingualNeural": "Macério (masculina, expressiva)",
}
DEFAULT_VOICE = "pt-BR-AntonioNeural"


class VoiceError(RuntimeError):
    pass


def synthesize(text: str, out: Path, voice: str = DEFAULT_VOICE, rate: int = 0, pitch: int = 0) -> Path:
    """Gera um MP3 com o texto narrado. rate/pitch em % / Hz (ex.: rate=10 = 10% mais rapido)."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Texto vazio")
    if len(text) > 3000:
        raise VoiceError("Texto muito longo para a narracao (max. 3000 caracteres)")
    try:
        import edge_tts
    except ImportError as e:
        raise VoiceError("Pacote edge-tts nao instalado (rode scripts\\instalar.bat de novo)") from e
    voice = voice if voice in VOICES else DEFAULT_VOICE
    try:
        comm = edge_tts.Communicate(text, voice, rate=f"{rate:+d}%", pitch=f"{pitch:+d}Hz")
        comm.save_sync(str(out))
    except Exception as e:  # noqa: BLE001 - rede/servico
        raise VoiceError(f"Nao consegui gerar a voz (precisa de internet): {e}") from e
    if not out.exists() or out.stat().st_size < 1000:
        raise VoiceError("O servico de voz nao devolveu audio")
    return out
