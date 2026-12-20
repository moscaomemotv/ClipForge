"""Configuracao central do ClipForge.

Tudo pode ser sobrescrito por variaveis de ambiente (prefixo CLIPFORGE_),
por exemplo: CLIPFORGE_WHISPER_MODEL=medium.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]          # .../ClipForge
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = Path(os.getenv("CLIPFORGE_DATA_DIR", ROOT_DIR / "data")).resolve()
MEDIA_DIR = DATA_DIR / "media"
OUTPUT_DIR = DATA_DIR / "outputs"
DB_PATH = DATA_DIR / "clipforge.db"
MODELS_DIR = Path(os.getenv("CLIPFORGE_MODELS_DIR", ROOT_DIR / "models")).resolve()
ASSETS_DIR = ROOT_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
LUTS_DIR = ASSETS_DIR / "luts"
TEMPLATES_DIR = Path(os.getenv("CLIPFORGE_TEMPLATES_DIR", ROOT_DIR / "templates")).resolve()
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

FFMPEG = os.getenv("CLIPFORGE_FFMPEG", "ffmpeg")
FFPROBE = os.getenv("CLIPFORGE_FFPROBE", "ffprobe")

# Whisper: em maquinas AMD/Intel o CTranslate2 roda na CPU (int8).
# "small" = rapido, "medium" = melhor qualidade, "large-v3" = maxima (lento em CPU).
WHISPER_MODEL = os.getenv("CLIPFORGE_WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("CLIPFORGE_WHISPER_DEVICE", "auto")      # auto | cpu | cuda
WHISPER_COMPUTE = os.getenv("CLIPFORGE_WHISPER_COMPUTE", "auto")    # auto | int8 | float16
WHISPER_THREADS = int(os.getenv("CLIPFORGE_WHISPER_THREADS", "0"))  # 0 = todos os nucleos
LANGUAGE = os.getenv("CLIPFORGE_LANGUAGE", "pt")

# Encoder de video: auto tenta h264_amf (AMD), h264_nvenc, h264_qsv e cai para libx264.
VIDEO_ENCODER = os.getenv("CLIPFORGE_VIDEO_ENCODER", "auto")

# Origens que podem usar o motor local: Vite, o proprio app e o site publicado na Vercel.
ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    "CLIPFORGE_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
).split(",") if o.strip()]
ALLOWED_ORIGIN_REGEX = os.getenv("CLIPFORGE_ALLOWED_ORIGIN_REGEX", r"https://([a-z0-9-]+\.)*vercel\.app")

HOST = os.getenv("CLIPFORGE_HOST", "127.0.0.1")
PORT = int(os.getenv("CLIPFORGE_PORT", "8000"))

for d in (DATA_DIR, MEDIA_DIR, OUTPUT_DIR, MODELS_DIR, FONTS_DIR, LUTS_DIR, TEMPLATES_DIR):
    d.mkdir(parents=True, exist_ok=True)
