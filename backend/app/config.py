"""Configuracao central do ClipForge.

Tudo pode ser sobrescrito por variaveis de ambiente (prefixo CLIPFORGE_),
por exemplo: CLIPFORGE_WHISPER_MODEL=medium.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]          # .../ClipForge


def _load_env_file(path: Path) -> None:
    """Le o arquivo .env da raiz (CHAVE=valor). Variaveis ja definidas no sistema tem prioridade.

    Os segredos (client secrets do Google/Meta/TikTok, chave de criptografia) ficam SO aqui,
    no seu PC: nunca vao para o frontend nem para o repositorio (.env esta no .gitignore).
    """
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, v = line.partition("=")
        k, v = k.strip().removeprefix("export ").strip(), v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
            v = v[1:-1]
        if k and k not in os.environ:
            os.environ[k] = v


_load_env_file(Path(os.getenv("CLIPFORGE_ENV_FILE", ROOT_DIR / ".env")))
BACKEND_DIR = ROOT_DIR / "backend"
DATA_DIR = Path(os.getenv("CLIPFORGE_DATA_DIR", ROOT_DIR / "data")).resolve()
MEDIA_DIR = DATA_DIR / "media"
OUTPUT_DIR = DATA_DIR / "outputs"
# Nuvem (Modal ou outro servidor com Docker): o motor fica na internet atras do site da Vercel.
CLOUD = os.getenv("CLIPFORGE_CLOUD", "0") == "1"
CPUS = int(os.getenv("CLIPFORGE_CPUS", "0"))                  # 0 = todos os nucleos da maquina
SELF_URL = os.getenv("CLIPFORGE_SELF_URL", "").rstrip("/")    # endereco direto do container (ver cloud_runtime)
# na nuvem o banco vivo fica no disco do container e a copia vai para DATA_DIR (ver cloud_runtime)
DB_PATH = Path(os.getenv("CLIPFORGE_DB_PATH", "/tmp/clipforge/clipforge.db" if CLOUD else DATA_DIR / "clipforge.db"))  # noqa: S108
UPLOAD_TMP = Path(os.getenv("CLIPFORGE_UPLOAD_TMP", "/tmp/clipforge/uploads" if CLOUD else DATA_DIR / "uploads"))  # noqa: S108
MODELS_DIR = Path(os.getenv("CLIPFORGE_MODELS_DIR", ROOT_DIR / "models")).resolve()
ASSETS_DIR = ROOT_DIR / "assets"
FONTS_DIR = ASSETS_DIR / "fonts"
LUTS_DIR = ASSETS_DIR / "luts"
TEMPLATES_DIR = Path(os.getenv("CLIPFORGE_TEMPLATES_DIR", DATA_DIR / "templates" if CLOUD else ROOT_DIR / "templates")).resolve()
FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

FFMPEG = os.getenv("CLIPFORGE_FFMPEG", "ffmpeg")
FFPROBE = os.getenv("CLIPFORGE_FFPROBE", "ffprobe")

# Whisper: em maquinas AMD/Intel o CTranslate2 roda na CPU (int8).
# "small" = rapido, "medium" = melhor qualidade, "large-v3" = maxima (lento em CPU).
WHISPER_MODEL = os.getenv("CLIPFORGE_WHISPER_MODEL", "small")
WHISPER_DEVICE = os.getenv("CLIPFORGE_WHISPER_DEVICE", "auto")      # auto | cpu | cuda
WHISPER_COMPUTE = os.getenv("CLIPFORGE_WHISPER_COMPUTE", "auto")    # auto | int8 | float16
WHISPER_THREADS = int(os.getenv("CLIPFORGE_WHISPER_THREADS", str(CPUS)))  # 0 = todos os nucleos
# Modelo de fala usado quando a tela nao escolhe: "parakeet" (mais rapido e preciso em portugues na CPU) ou um
# Whisper. Quem ja tinha definido CLIPFORGE_WHISPER_MODEL continua nele. O WHISPER_MODEL e tambem a reserva.
SPEECH_MODEL = os.getenv("CLIPFORGE_SPEECH_MODEL") or os.getenv("CLIPFORGE_WHISPER_MODEL") or "parakeet"
LANGUAGE = os.getenv("CLIPFORGE_LANGUAGE", "pt")

# Encoder de video: auto tenta h264_amf (AMD), h264_nvenc, h264_qsv e cai para libx264.
VIDEO_ENCODER = os.getenv("CLIPFORGE_VIDEO_ENCODER", "auto")

# Origens que podem usar o motor local: Vite, o proprio app e o site publicado na Vercel.
ALLOWED_ORIGINS = [o.strip() for o in os.getenv(
    "CLIPFORGE_ALLOWED_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000",
).split(",") if o.strip()]
# So o projeto "clip-forge" da Vercel do marcelo: producao (URL fixa clip-forge-rose.vercel.app) e
# previews do time marcelo-0a91. Antes aceitava qualquer "clip-forge*.vercel.app", inclusive de outras pessoas.
ALLOWED_ORIGIN_REGEX = os.getenv(
    "CLIPFORGE_ALLOWED_ORIGIN_REGEX",
    r"https://clip-forge-rose\.vercel\.app|https://clip-forge-[a-z0-9-]+-marcelo-0a91\.vercel\.app",
)

# ---------------------------------------------------------------- conta (login) e redes sociais
# Login: Supabase Auth, conversado SO pelo backend (o navegador recebe apenas um cookie httpOnly).
# A chave publishable/anon e publica por design; a protecao dos dados vem do RLS no Supabase.
SUPABASE_URL = os.getenv("CLIPFORGE_SUPABASE_URL", "").rstrip("/")
SUPABASE_ANON_KEY = os.getenv("CLIPFORGE_SUPABASE_ANON_KEY", "")
# auto = liga o login quando SUPABASE_URL e a chave estao no .env | on | off
LOGIN_MODE = os.getenv("CLIPFORGE_LOGIN", "auto").lower()
AUTH_ENABLED = LOGIN_MODE == "on" or (LOGIN_MODE == "auto" and bool(SUPABASE_URL and SUPABASE_ANON_KEY))
# Contas administradoras (tudo liberado), separadas por virgula. So valem com o e-mail VERIFICADO
# pelo provedor (Google/Apple/codigo por e-mail); a decisao e do backend, nunca do navegador.
ADMIN_EMAILS = {e.strip().lower() for e in os.getenv("CLIPFORGE_ADMIN_EMAILS", "").split(",") if e.strip()}
# Alternativa sem escrever o e-mail no codigo: SHA-256 do e-mail em minusculas.
ADMIN_EMAILS_SHA256 = {h.strip().lower() for h in os.getenv("CLIPFORGE_ADMIN_EMAILS_SHA256", "").split(",") if h.strip()}
# Na nuvem so entram os administradores e estes e-mails (o credito gratis e um so para todo mundo).
ALLOWED_EMAILS = {e.strip().lower() for e in os.getenv("CLIPFORGE_ALLOWED_EMAILS", "").split(",") if e.strip()}
SESSION_DAYS = int(os.getenv("CLIPFORGE_SESSION_DAYS", "30"))
# Chave que criptografa os tokens das redes no disco. Vazio = gerada em data/.secret_key na 1a execucao.
SECRET_KEY = os.getenv("CLIPFORGE_SECRET_KEY", "")
# Endereco publico do motor usado nos redirecionamentos OAuth (cadastre o mesmo nos apps do Google/Meta/TikTok).
PUBLIC_URL = os.getenv("CLIPFORGE_PUBLIC_URL", "").rstrip("/")

GOOGLE_CLIENT_ID = os.getenv("CLIPFORGE_GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.getenv("CLIPFORGE_GOOGLE_CLIENT_SECRET", "")
META_APP_ID = os.getenv("CLIPFORGE_META_APP_ID", "")
META_APP_SECRET = os.getenv("CLIPFORGE_META_APP_SECRET", "")
META_GRAPH_VERSION = os.getenv("CLIPFORGE_META_GRAPH_VERSION", "v23.0")
TIKTOK_CLIENT_KEY = os.getenv("CLIPFORGE_TIKTOK_CLIENT_KEY", "")
TIKTOK_CLIENT_SECRET = os.getenv("CLIPFORGE_TIKTOK_CLIENT_SECRET", "")

SFX_DIR = ASSETS_DIR / "sfx"
MUSIC_DIR = ASSETS_DIR / "music"
# B-roll pela fala: sua biblioteca de imagens/videos (pastas por tema) + cache das buscas gratis
BROLL_DIR = Path(os.getenv("CLIPFORGE_BROLL_DIR", ASSETS_DIR / "broll")).resolve()
BROLL_CACHE = DATA_DIR / "broll_cache"
# Roteiro pela fala: um modelo local do Ollama (gratis) refina a interpretacao, se estiver rodando
LLM_ENABLED = os.getenv("CLIPFORGE_LLM", "auto") != "off"
LLM_URL = os.getenv("CLIPFORGE_LLM_URL", "http://127.0.0.1:11434").rstrip("/")
LLM_MODEL = os.getenv("CLIPFORGE_LLM_MODEL", "qwen2.5:3b")
LLM_TIMEOUT = float(os.getenv("CLIPFORGE_LLM_TIMEOUT", "90"))
PEXELS_API_KEY = os.getenv("CLIPFORGE_PEXELS_API_KEY", os.getenv("PEXELS_API_KEY", ""))  # opcional e gratis

# IA local para roteiro e figuras (core/local_ai.py). Na nuvem fica no volume, para nao baixar a cada vez que liga.
LOCAL_AI = os.getenv("CLIPFORGE_LOCAL_AI", "on").lower() != "off"
LOCAL_AI_DIR = Path(os.getenv("CLIPFORGE_LOCAL_AI_DIR", (DATA_DIR if CLOUD else MODELS_DIR) / "ia")).resolve()

HOST = os.getenv("CLIPFORGE_HOST", "127.0.0.1")
PORT = int(os.getenv("CLIPFORGE_PORT", "8000"))

if CLOUD and not (AUTH_ENABLED and PUBLIC_URL.startswith("https://") and (ADMIN_EMAILS or ADMIN_EMAILS_SHA256)):
    # sem isto qualquer pessoa na internet usaria o motor sem login
    raise RuntimeError("Na nuvem o login e obrigatorio: defina CLIPFORGE_SUPABASE_URL, CLIPFORGE_SUPABASE_ANON_KEY, "
                       "CLIPFORGE_PUBLIC_URL (https) e CLIPFORGE_ADMIN_EMAILS.")

for d in (DATA_DIR, MEDIA_DIR, OUTPUT_DIR, MODELS_DIR, FONTS_DIR, LUTS_DIR, TEMPLATES_DIR, SFX_DIR, MUSIC_DIR, BROLL_DIR):
    d.mkdir(parents=True, exist_ok=True)
