"""Narracao com voz de IA da area YouTube. Usa o mesmo motor da area Voz (modules/voice):

- vozes locais (Piper, offline), vozes online (Edge, precisa de internet) e a voz clonada do usuario;
- sem voz escolhida, usa a voz padrao que o usuario salvou na pagina Voz.
Ids antigos do Edge sem prefixo ("pt-BR-AntonioNeural") continuam funcionando.
"""
from __future__ import annotations

from pathlib import Path

from ..voice import profiles, studio
from ..voice.engines import EDGE_VOICES, VoiceError  # noqa: F401  (VoiceError e usado pelo pipeline)

VOICES = {k: v["label"] for k, v in EDGE_VOICES.items()}
DEFAULT_VOICE = ""  # vazio = voz padrao do usuario (pagina Voz)


def synthesize(text: str, out: Path, voice: str | None = None, rate: int = 0, pitch: int = 0,
               owner: str = "local") -> Path:
    """Gera um MP3 com o texto narrado. rate em % (10 = 10% mais rapido); pitch em Hz nos ids antigos
    do Edge e em semitons nos ids novos ("piper:...", "edge:...", "clone:...")."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Texto vazio")
    if len(text) > 3000:
        raise VoiceError("Texto muito longo para a narracao (max. 3000 caracteres)")
    st = profiles.get_settings(owner)
    ref = voice or st["default_voice"]
    semitones = float(pitch) / 8.0 if ":" not in ref else float(pitch)
    res = studio.synthesize(text, out, ref, owner, int(rate or 0), semitones,
                            float(st.get("exaggeration") or 0.5))
    return res["path"]
