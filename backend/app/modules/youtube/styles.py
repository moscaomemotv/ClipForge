"""Estilos de video para a area YouTube.

Cada estilo combina: cortes de silencio, cor (LUT/saturacao), zooms, legenda, tratamento de voz,
efeitos sonoros (onde e quais) e trilha de fundo com ducking. "auto" escolhe o estilo pelo
conteudo da fala (palavras por minuto e vocabulario).
"""
from __future__ import annotations

import copy
import re
from typing import Any

# Tratamentos de voz (somados a cadeia do audio_chain). "extra" entra antes do loudnorm.
VOICE_PRESETS: dict[str, dict[str, Any]] = {
    "natural": {"label": "Natural", "audio": {"denoise": "light", "eq": True, "compressor": True, "deesser": True}},
    "estudio": {"label": "Voz de estúdio", "audio": {
        "denoise": "strong", "eq": True, "compressor": True, "deesser": True,
        "extra": "equalizer=f=120:t=q:w=0.9:g=2,acompressor=threshold=0.125:ratio=2:attack=15:release=200:makeup=1.2"}},
    "radio": {"label": "Rádio / podcast", "audio": {
        "denoise": "strong", "eq": True, "compressor": True, "deesser": True,
        "extra": "equalizer=f=100:t=q:w=1.0:g=3,equalizer=f=5000:t=q:w=1.0:g=1.5,"
                 "acompressor=threshold=0.063:ratio=4:attack=5:release=90:makeup=1.8"}},
    "clara": {"label": "Clara (tutorial)", "audio": {
        "denoise": "light", "eq": True, "compressor": True, "deesser": True,
        "extra": "equalizer=f=2500:t=q:w=1.4:g=2"}},
    "grave": {"label": "Grave cinematográfica", "audio": {
        "denoise": "light", "eq": True, "compressor": True, "deesser": True,
        "extra": "equalizer=f=90:t=q:w=0.8:g=3.5,equalizer=f=8000:t=q:w=1.0:g=-1"}},
}

STYLES: dict[str, dict[str, Any]] = {
    "vlog": {
        "label": "Vlog / Lifestyle", "emoji": "🎒",
        "description": "Cortes ágeis, cor quente, zooms leves, whoosh nas trocas e trilha alegre baixinha.",
        "autoedit": {"silence": {"min_silence": 0.4}, "color": {"saturation": 1.15, "lut": "Quente.cube", "strength": 1.0},
                     "motion": {"intensity": 1.0}, "captions": {"enabled": False}},
        "voice": "natural",
        "sfx": {"zoom": ["swipe", "pop"], "cut": [], "intro": "riser", "density": 0.6, "volume": 0.55},
        "music": {"mood": "alegre", "volume": 0.12, "duck": 0.35},
    },
    "podcast": {
        "label": "Podcast / Entrevista", "emoji": "🎙️",
        "description": "Pausas preservadas, voz de rádio, quase sem efeitos. Foco total na conversa.",
        "autoedit": {"silence": {"min_silence": 0.8, "padding": 0.18}, "color": {"saturation": 1.05},
                     "motion": {"intensity": 0.6, "punch_in": False}, "captions": {"enabled": False}},
        "voice": "radio",
        "sfx": {"zoom": [], "cut": [], "intro": None, "density": 0.0, "volume": 0.4},
        "music": {"mood": "podcast", "volume": 0.0, "duck": 0.3},
    },
    "tutorial": {
        "label": "Tutorial / Aula", "emoji": "🧑‍🏫",
        "description": "Corta todas as pausas, legenda limpa, voz clara, clique nos zooms e lo-fi de fundo.",
        "autoedit": {"silence": {"min_silence": 0.35, "remove_fillers": True}, "color": {"lut": "Claro_Limpo.cube"},
                     "motion": {"intensity": 0.8}, "captions": {"enabled": True, "style": {"preset": "minimal"}}},
        "voice": "clara",
        "sfx": {"zoom": ["click"], "cut": [], "intro": "ding", "density": 0.5, "volume": 0.5},
        "music": {"mood": "lofi", "volume": 0.08, "duck": 0.3},
    },
    "gaming": {
        "label": "Gaming / React", "emoji": "🎮",
        "description": "Cores vivas, zooms fortes, glitch e boom nos momentos de ênfase, legenda viral.",
        "autoedit": {"silence": {"min_silence": 0.35}, "color": {"saturation": 1.28, "lut": "Vibrante.cube"},
                     "motion": {"intensity": 1.5}, "captions": {"enabled": True, "style": {"preset": "viral"}}},
        "voice": "estudio",
        "sfx": {"zoom": ["glitch", "boom", "whoosh"], "cut": ["swipe"], "intro": "bass_drop", "density": 0.9,
                "volume": 0.6},
        "music": {"mood": "energia", "volume": 0.1, "duck": 0.3},
    },
    "documentario": {
        "label": "Documentário / Storytelling", "emoji": "🎬",
        "description": "Look cinema teal & orange, zoom lento, voz grave, trilha cinematográfica.",
        "autoedit": {"silence": {"min_silence": 0.6, "padding": 0.16},
                     "color": {"lut": "Cinematico_TealOrange.cube", "saturation": 1.05},
                     "motion": {"intensity": 0.5, "punch_in": False}, "captions": {"enabled": False}},
        "voice": "grave",
        "sfx": {"zoom": ["whoosh"], "cut": [], "intro": "boom", "density": 0.3, "volume": 0.45},
        "music": {"mood": "cinematico", "volume": 0.11, "duck": 0.3},
    },
    "motivacional": {
        "label": "Motivacional / Negócios", "emoji": "🔥",
        "description": "Punch-ins fortes, riser e bass drop, legenda de impacto e trilha épica.",
        "autoedit": {"silence": {"min_silence": 0.35}, "color": {"saturation": 1.12, "lut": "Cinematico_TealOrange.cube"},
                     "motion": {"intensity": 1.4}, "captions": {"enabled": True, "style": {"preset": "highlight"}}},
        "voice": "estudio",
        "sfx": {"zoom": ["boom", "whoosh"], "cut": [], "intro": "riser", "density": 0.7, "volume": 0.55},
        "music": {"mood": "epico", "volume": 0.12, "duck": 0.3},
    },
    "marketing": {
        "label": "Marketing / Vendas", "emoji": "📈",
        "description": "Imagens, motions e sons escolhidos pelo que você fala: dinheiro, oferta, prazo, chamada para ação.",
        "autoedit": {"silence": {"min_silence": 0.35, "remove_fillers": True},
                     "color": {"saturation": 1.14, "lut": "Vibrante.cube", "strength": 0.9},
                     "motion": {"intensity": 1.15}, "captions": {"enabled": True, "style": {"preset": "highlight"}},
                     "broll": {"enabled": True, "density": 0.65, "mode": "auto", "sfx": True, "motion": True}},
        "voice": "estudio",
        "sfx": {"zoom": ["whoosh", "pop"], "cut": [], "intro": "riser", "density": 0.35, "volume": 0.55},
        "music": {"mood": "energia", "volume": 0.09, "duck": 0.3},
    },
    "humor": {
        "label": "Humor / Entretenimento", "emoji": "😂",
        "description": "Pop e ding nos momentos engraçados, cores vivas, ritmo rápido e legenda viral.",
        "autoedit": {"silence": {"min_silence": 0.3}, "color": {"saturation": 1.22},
                     "motion": {"intensity": 1.3}, "captions": {"enabled": True, "style": {"preset": "viral"}}},
        "voice": "natural",
        "sfx": {"zoom": ["pop", "ding", "swipe"], "cut": ["pop"], "intro": "ding", "density": 1.0, "volume": 0.6},
        "music": {"mood": "humor", "volume": 0.0, "duck": 0.3},
    },
}

_KEYWORDS = {
    "marketing": r"\b(oferta|desconto|promo[cç][aã]o|cupom|link na bio|link da bio|clique|compre|garanta|garantia|"
                 r"cliente|vagas|b[oô]nus|produto|lan[cç]amento|tr[aá]fego|an[uú]ncio|funil|convers[aã]o|"
                 r"faturamento|faturar|r\$\s?\d+)\b",
    "gaming": r"\b(jogo|game|gameplay|partida|fase|boss|minecraft|free ?fire|gta|fortnite|valorant|ranked|skin|live)\b",
    "tutorial": r"\b(passo|tutorial|aprender|configurar|clique|instalar|aula|exemplo|primeiro|segundo|como fazer|dica)\b",
    "motivacional": r"\b(sucesso|dinheiro|neg[oó]cio|empreend|vender|vendas|meta|disciplina|mentalidade|milh[aã]o|investir)\b",
    "documentario": r"\b(hist[oó]ria|s[eé]culo|descobr|mist[eé]rio|guerra|caso|investiga|anos depois|em \d{4})\b",
    "humor": r"\b(kkk+|haha+|rsrs|engra[cç]ad|zoeira|piada|meme|rindo)\b",
    "podcast": r"\b(epis[oó]dio|convidad|podcast|entrevista|bate-papo|seja bem-vindo|sejam bem-vindos)\b",
}


def detect_style(words: list[dict[str, Any]], duration: float) -> tuple[str, dict[str, Any]]:
    """Escolhe um estilo pelo vocabulario e ritmo da fala. Devolve (estilo, motivos)."""
    text = " ".join(w["w"] for w in words).lower()
    scores = {k: len(re.findall(rx, text)) for k, rx in _KEYWORDS.items()}
    wpm = len(words) / max(duration / 60, 0.1)
    if duration > 25 * 60:
        scores["podcast"] += 3
    if wpm > 175:
        scores["gaming"] += 1
        scores["humor"] += 1
    best = max(scores, key=lambda k: scores[k])
    style = best if scores[best] >= 2 else "vlog"
    return style, {"palavras_por_minuto": round(wpm), "pontos": scores}


def _deep_merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def resolve(style_id: str, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    st = STYLES.get(style_id) or STYLES["vlog"]
    return _deep_merge({"id": style_id if style_id in STYLES else "vlog", **st}, overrides or {})


def public() -> dict[str, Any]:
    return {"styles": {k: {**{kk: v[kk] for kk in ("label", "emoji", "description", "voice", "sfx", "music")},
                           "broll": bool(v.get("autoedit", {}).get("broll", {}).get("enabled"))}
                       for k, v in STYLES.items()},
            "voices": {k: v["label"] for k, v in VOICE_PRESETS.items()}}
