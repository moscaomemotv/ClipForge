"""ClipForge API (FastAPI). Rode com:  uv run python -m app.main"""
from __future__ import annotations

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import accounts, auth, cloud, cloud_runtime, config, db, lan, worker
from . import publish as _publish  # noqa: F401  (registra o job de publicacao)
from .core import brands, ffmpeg, local_ai, media, motion_engine, music, qc, scene_planner, sfx, subtitles, templates, theme
from .core.transcribe import words_in_range
from .modules import captions
from .modules.autoedit import color as ae_color
from .modules.autoedit import pipeline as ae_pipeline
from .modules.clips import pipeline as _clips  # noqa: F401  (registra os jobs)
from .modules.social import pipeline as social
from .modules.youtube import pipeline as yt
from .modules.youtube import styles as yt_styles
from .modules.youtube import voice as yt_voice  # noqa: F401
from .modules.voice import api as voice_api
from .modules.voice import studio as _voice_studio  # noqa: F401  (registra os jobs de voz)
from .modules.text2video import api as t2v_api
from .modules.text2video import project as _t2v_project  # noqa: F401  (registra os jobs do Texto para Video)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

@asynccontextmanager
async def lifespan(_app: FastAPI):
    from .core.luts import ensure_luts

    cloud_runtime.start()
    db.init_db()
    ensure_luts()
    sfx.ensure_sfx()
    threading.Thread(target=music.ensure_music, name="trilhas", daemon=True).start()
    worker.start()
    yield
    cloud_runtime.stop()


app = FastAPI(title="ClipForge", version="0.6.0", lifespan=lifespan,
              docs_url=None, redoc_url=None, openapi_url=None)  # sem /docs publico
# modo celular: aparelhos da rede precisam do codigo (o proprio PC nao)
app.middleware("http")(lan.guard)
# login (quando o Supabase esta no .env) + bloqueio de POST vindo de outros sites
app.middleware("http")(auth.guard)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    if request.url.path.startswith(("/auth/", "/api/accounts", "/api/cloud")):
        resp.headers["Cache-Control"] = "no-store"
    elif config.CLOUD:   # o CDN da Vercel fica no meio: nada de uma conta pode ficar guardado la
        resp.headers.setdefault("Cache-Control", "private, no-cache")
    return resp


# A interface pode rodar aqui mesmo (127.0.0.1:8000), no Vite (5173) ou publicada na Vercel.
app.add_middleware(CORSMiddleware, allow_origins=config.ALLOWED_ORIGINS,
                   allow_origin_regex=config.ALLOWED_ORIGIN_REGEX,
                   allow_methods=["*"], allow_headers=["*"],
                   # o site da Vercel manda o cookie de login do motor (credentials: include)
                   allow_credentials=True,
                   # Chrome pede permissao extra quando um site publico (Vercel) chama o 127.0.0.1
                   allow_private_network=True)


def _404(fn, *a):
    try:
        return fn(*a)
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e


# ------------------------------------------------------------------ sistema

@app.get("/api/ping")
def ping() -> dict[str, Any]:
    """Resposta leve e publica: o site usa para saber se a nuvem ja ligou."""
    return {"ok": True, "cloud": config.CLOUD}


@app.get("/api/health")
def health() -> dict[str, Any]:
    from .core.transcribe import _device

    ok = ffmpeg.which_ffmpeg()
    return {"ok": ok, "ffmpeg": ok, "encoder": ffmpeg.video_encoder() if ok else None,
            "whisper_model": config.SPEECH_MODEL,
            "whisper_device": "cpu/int8" if config.SPEECH_MODEL == "parakeet" else "/".join(_device()),
            "data_dir": str(config.DATA_DIR), "motion_engine": motion_engine.available()}


@app.get("/api/presets")
def presets() -> dict[str, Any]:
    return {"default_style": subtitles.DEFAULT_STYLE, "presets": subtitles.PRESETS,
            "fonts": subtitles.FONT_FILES, "luts": ae_color.list_luts(),
            "autoedit_defaults": ae_pipeline.DEFAULTS,
            "default_model": config.SPEECH_MODEL,
            "whisper_models": ["parakeet", "tiny", "base", "small", "medium", "large-v3", "large-v3-turbo"]}


@app.get("/api/templates")
def list_templates() -> list[dict[str, Any]]:
    return templates.load_all()


class TemplateSave(BaseModel):
    id: str
    name: str
    category: str = "Meus templates"
    description: str = ""
    tags: list[str] = Field(default_factory=list)
    accent: str | None = None
    reframe: str = "auto"
    caption: dict[str, Any] = Field(default_factory=dict)
    motion: dict[str, Any] = Field(default_factory=dict)
    sample: str | None = None
    reference: dict[str, Any] | None = None


@app.post("/api/templates")
def save_template(body: TemplateSave) -> dict[str, Any]:
    return templates.save(body.model_dump())


# ------------------------------------------------------------------ marcas, imagens e revisao

ASSET_EXT = {".png", ".jpg", ".jpeg", ".webp"}


@app.post("/api/assets/upload")
def upload_asset(file: UploadFile = File(...)) -> dict[str, str]:
    """Imagens (logo, prints para os templates). Ficam em data/assets."""
    import uuid

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ASSET_EXT:
        raise HTTPException(400, "Envie uma imagem PNG, JPG ou WEBP.")
    d = config.DATA_DIR / "assets"
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{uuid.uuid4().hex[:12]}{ext}"
    with out.open("wb") as f:
        while chunk := file.file.read(1 << 20):
            f.write(chunk)
            if f.tell() > 20_000_000:
                f.close()
                out.unlink(missing_ok=True)
                raise HTTPException(400, "Imagem muito grande (max. 20 MB).")
    return {"url": media.file_url(out)}


@app.get("/api/brands")
def list_brands() -> list[dict[str, Any]]:
    return brands.load_all()


@app.post("/api/brands")
def save_brand(body: dict[str, Any]) -> dict[str, Any]:
    return brands.save(body)


@app.delete("/api/brands/{brand_id}")
def delete_brand(brand_id: str) -> dict[str, bool]:
    return {"ok": brands.delete(brand_id)}


class QCReq(BaseModel):
    video: str                       # /files/... do video pronto
    media_id: str | None = None      # + start/end: gera o audio original para o A/B
    start: float | None = None
    end: float | None = None
    lufs: float = -14.0


@app.post("/api/qc")
def quality_check(req: QCReq) -> dict[str, Any]:
    target = (config.DATA_DIR / req.video.split("?")[0].removeprefix("/files/")).resolve()
    if config.DATA_DIR not in target.parents or not target.is_file():
        raise HTTPException(404, "Video nao encontrado")
    res = qc.run_qc(target, req.lufs)
    if req.media_id and req.start is not None and req.end is not None:
        try:
            src = media.source_path(req.media_id)
            orig = qc.original_audio(src, req.start, req.end, target.with_name(target.stem + "_original.m4a"))
            res["original_audio"] = media.file_url(orig)
        except Exception:  # noqa: BLE001 - o A/B e opcional
            res["original_audio"] = None
    return res


@app.get("/api/lan")
def lan_info(request: Request) -> dict[str, Any]:
    """Link + QR code para abrir no celular. So o proprio PC ve o codigo."""
    if not lan.is_local(request):
        raise HTTPException(403, "Disponivel so no PC")
    return lan.info()


# ------------------------------------------------------------------ midias

@app.get("/api/media")
def list_media() -> list[dict[str, Any]]:
    return media.list_media()


@app.post("/api/media/upload")
def upload(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        return media.save_upload(file.file, file.filename or "video.mp4")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except ffmpeg.FFmpegError as e:
        raise HTTPException(400, f"Video invalido: {e}") from e


# Envio em partes: o site da Vercel limita o tamanho e o tempo de cada pedido, e um video grande
# passa disso. Cada parte pode ser repetida se a internet cair.
CHUNK_MAX = 8 * 1024 * 1024
UPLOAD_MAX = int(os.getenv("CLIPFORGE_UPLOAD_MAX_GB", "10")) * 1024 ** 3


class UploadStart(BaseModel):
    name: str = Field(min_length=1, max_length=300)
    size: int = Field(gt=0)


def _upload_part(upload_id: str) -> Path:
    if not (upload_id.isascii() and upload_id.isalnum()):
        raise HTTPException(404, "Envio nao encontrado")
    p = config.UPLOAD_TMP / f"{upload_id}.part"
    if not p.is_file():
        raise HTTPException(404, "O envio foi interrompido. Escolha o video de novo.")
    return p


@app.post("/api/uploads")
def upload_start(body: UploadStart) -> dict[str, Any]:
    if Path(body.name).suffix.lower() not in media.VIDEO_EXTS:
        raise HTTPException(400, "Formato nao suportado. Envie MP4, MOV, MKV ou WEBM.")
    if body.size > UPLOAD_MAX:
        raise HTTPException(400, f"Video muito grande (max. {UPLOAD_MAX >> 30} GB).")
    config.UPLOAD_TMP.mkdir(parents=True, exist_ok=True)
    for old in config.UPLOAD_TMP.glob("*.part"):   # envios abandonados
        if time.time() - old.stat().st_mtime > 6 * 3600:
            old.unlink(missing_ok=True)
    upload_id = media.new_media_id()
    (config.UPLOAD_TMP / f"{upload_id}.part").touch()
    return {"id": upload_id, "chunk": 4 * 1024 * 1024}


@app.put("/api/uploads/{upload_id}")
async def upload_chunk(upload_id: str, offset: int, request: Request) -> dict[str, int]:
    part = _upload_part(upload_id)
    data = bytearray()
    async for piece in request.stream():
        data += piece
        if len(data) > CHUNK_MAX:
            raise HTTPException(413, "Parte grande demais")
    size = part.stat().st_size
    # parte repetida (a resposta anterior se perdeu): regrava no mesmo lugar. Buraco no meio: avisa onde parou
    if offset < 0 or offset > size:
        return {"received": size}
    if offset + len(data) > UPLOAD_MAX:
        raise HTTPException(413, "Video muito grande")
    with part.open("r+b") as f:
        f.seek(offset)
        f.write(data)
    return {"received": max(size, offset + len(data))}


@app.post("/api/uploads/{upload_id}/finish")
def upload_finish(upload_id: str, body: UploadStart) -> dict[str, Any]:
    part = _upload_part(upload_id)
    if part.stat().st_size != body.size:
        raise HTTPException(409, "O envio ficou incompleto. Tente de novo.")
    ext = Path(body.name).suffix.lower()
    if ext not in media.VIDEO_EXTS:
        raise HTTPException(400, "Formato nao suportado.")
    src = part.rename(part.with_suffix(ext))
    try:
        return media.register_file(src, Path(body.name).name)
    except (ValueError, ffmpeg.FFmpegError) as e:
        raise HTTPException(400, f"Video invalido: {e}") from e
    finally:
        src.unlink(missing_ok=True)


@app.get("/api/media/{media_id}")
def get_media(media_id: str) -> dict[str, Any]:
    return media.public_meta(_404(media.get_meta, media_id))


@app.delete("/api/media/{media_id}")
def delete_media(media_id: str) -> dict[str, bool]:
    _404(media.get_meta, media_id)
    media.delete_media(media_id)
    return {"ok": True}


# ------------------------------------------------------------------ jobs

@app.get("/api/jobs")
def jobs() -> list[dict[str, Any]]:
    return db.list_jobs()


@app.get("/api/jobs/{job_id}")
def job(job_id: str) -> dict[str, Any]:
    j = db.get_job(job_id)
    if not j:
        raise HTTPException(404, "Job nao encontrado")
    return j


def _job_files(j: dict[str, Any]) -> list[Path]:
    """Videos/legendas gerados por um job (para o ZIP)."""
    r = j.get("result") or {}
    items = r.get("clips") if isinstance(r.get("clips"), list) else [r]
    out: list[Path] = []
    for it in items:
        for key in ("video", "srt"):
            url = (it or {}).get(key)
            if isinstance(url, str) and url.startswith("/files/"):
                f = (config.DATA_DIR / url[len("/files/"):].split("?")[0]).resolve()
                if config.DATA_DIR in f.parents and f.is_file() and f not in out:
                    out.append(f)
    return out


@app.get("/api/jobs/{job_id}/zip")
def job_zip(job_id: str) -> FileResponse:
    """Baixa todos os arquivos de um job (ex.: todos os cortes) num ZIP."""
    import zipfile

    j = db.get_job(job_id)
    if not j or j["status"] != "done":
        raise HTTPException(404, "Job nao encontrado ou ainda nao terminou")
    files_ = _job_files(j)
    if not files_:
        raise HTTPException(404, "Esse job nao gerou arquivos")
    out = config.OUTPUT_DIR / "zips" / f"clipforge-{j['kind']}-{job_id[:8]}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:  # video ja e comprimido
        used: set[str] = set()
        for i, f in enumerate(files_, 1):
            name = f.name if f.name not in used else f"{i:02d}_{f.name}"
            used.add(name)
            z.write(f, name)
    return FileResponse(out, filename=out.name, media_type="application/zip")


@app.post("/api/jobs/{job_id}/cancel")
def cancel(job_id: str) -> dict[str, bool]:
    worker.cancel(job_id)
    return {"ok": True}


# ------------------------------------------------------------------ legendagem

class TranscribeReq(BaseModel):
    media_id: str
    model: str | None = None
    initial_prompt: str | None = None
    style: dict[str, Any] | None = None
    force: bool = False
    render: bool = False           # True = ja gera o video legendado no mesmo job


@app.post("/api/captions/transcribe")
def captions_transcribe(req: TranscribeReq) -> dict[str, Any]:
    _404(media.get_meta, req.media_id)
    return worker.submit("transcribe", req.model_dump())


@app.get("/api/captions/{media_id}")
def captions_get(media_id: str) -> dict[str, Any]:
    _404(media.get_meta, media_id)
    caps = captions.load_captions(media_id)
    if not caps:
        raise HTTPException(404, "Ainda nao ha legenda para este video.")
    return caps


class CaptionsSave(BaseModel):
    blocks: list[dict[str, Any]]
    style: dict[str, Any] = Field(default_factory=dict)


@app.put("/api/captions/{media_id}")
def captions_save(media_id: str, body: CaptionsSave) -> dict[str, Any]:
    _404(media.get_meta, media_id)
    return captions.save_captions(media_id, body.blocks, body.style)


class Regroup(BaseModel):
    style: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/captions/{media_id}/regroup")
def captions_regroup(media_id: str, body: Regroup) -> dict[str, Any]:
    """Refaz a quebra em blocos com o novo estilo (palavras por bloco etc.)."""
    _404(media.get_meta, media_id)
    caps = captions.load_captions(media_id)
    if not caps:
        return _404(captions.default_captions, media_id, body.style)
    st = subtitles.resolve_style(body.style)
    words = [w for b in caps["blocks"] for w in b["words"]]
    blocks = subtitles.build_blocks(words, st["words_per_block"], st["max_chars"])
    return captions.save_captions(media_id, blocks, st)


class RenderReq(BaseModel):
    media_id: str
    blocks: list[dict[str, Any]] | None = None
    style: dict[str, Any] | None = None


@app.post("/api/captions/render")
def captions_render(req: RenderReq) -> dict[str, Any]:
    _404(media.get_meta, req.media_id)
    return worker.submit("captions_render", req.model_dump())


@app.get("/api/captions/{media_id}/export/{fmt}")
def captions_export(media_id: str, fmt: str) -> PlainTextResponse:
    meta = _404(media.get_meta, media_id)
    caps = captions.load_captions(media_id)
    if not caps:
        raise HTTPException(404, "Ainda nao ha legenda para este video.")
    try:
        text = captions.export_text(caps, fmt, meta["width"], meta["height"])
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    name = ffmpeg.safe_name(Path(meta["name"]).stem) + f".{fmt}"
    return PlainTextResponse(text, headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ------------------------------------------------------------------ cortes

class ClipsReq(BaseModel):
    media_id: str | None = None
    url: str | None = None
    n_clips: int = Field(5, ge=1, le=20)
    min_dur: float = Field(20, ge=5, le=120)
    max_dur: float = Field(60, ge=10, le=180)
    reframe: str = "auto"          # auto | center | fit | split
    captions: bool = True
    style: dict[str, Any] | None = None
    template: str | None = None    # id de um template da pasta /templates
    motion: dict[str, Any] | None = None
    content: dict[str, Any] | None = None   # textos/imagens das camadas de motion graphics
    auto_content: bool = True            # roteiro pela fala preenche o template (prints, numeros, lista)
    online_images: bool = False          # prints com foto gratis da internet (Openverse/Pexels)
    sfx: bool = True                     # efeitos sonoros nos momentos do roteiro
    remove_burned_subs: bool = True      # apaga legenda que ja vem queimada no video
    brand_id: str | None = None
    director: dict[str, Any] | None = None   # {"intensity": sutil|equilibrada|dinamica|off, "scenes": [...]}
    model: str | None = None


@app.post("/api/clips/run")
def clips_run(req: ClipsReq, request: Request) -> dict[str, Any]:
    req.n_clips = min(req.n_clips, int(auth.features(request)["max_clips"]))
    if not req.media_id and not req.url:
        raise HTTPException(400, "Envie um video ou cole um link.")
    if req.max_dur <= req.min_dur:
        raise HTTPException(400, "A duracao maxima precisa ser maior que a minima.")
    return worker.submit("clips", req.model_dump())


class ClipRenderReq(BaseModel):
    media_id: str
    start: float
    end: float
    reframe: str = "auto"
    captions: bool = True
    style: dict[str, Any] | None = None
    template: str | None = None
    motion: dict[str, Any] | None = None
    title: str | None = None       # texto do gancho quando o template usa "auto"
    content: dict[str, Any] | None = None
    auto_content: bool = True            # roteiro pela fala preenche o template (prints, numeros, lista)
    online_images: bool = False          # prints com foto gratis da internet (Openverse/Pexels)
    sfx: bool = True                     # efeitos sonoros nos momentos do roteiro
    remove_burned_subs: bool = True      # apaga legenda que ja vem queimada no video
    brand_id: str | None = None
    director: dict[str, Any] | None = None   # {"intensity": sutil|equilibrada|dinamica|off, "scenes": [...]}


@app.post("/api/clips/render")
def clip_render(req: ClipRenderReq) -> dict[str, Any]:
    _404(media.get_meta, req.media_id)
    return worker.submit("clip_render", req.model_dump())


# ------------------------------------------------------------------ diretor de edicao

class DirectorPlanReq(BaseModel):
    media_id: str
    start: float
    end: float
    template: str | None = None
    style: dict[str, Any] | None = None
    intensity: str = "equilibrada"
    title: str = ""
    scenes: list[dict[str, Any]] | None = None   # edicoes da interface (remover/trocar tipo)


@app.get("/api/director/options")
def director_options() -> dict[str, Any]:
    return {"intensities": [{"id": "off", "name": "Desligada"}, {"id": "sutil", "name": "Sutil"},
                            {"id": "equilibrada", "name": "Equilibrada"}, {"id": "dinamica", "name": "Dinâmica"}],
            "types": [{"id": k, "name": v} for k, v in scene_planner.TYPE_NAMES.items()]}


@app.post("/api/director/plan")
def director_plan(req: DirectorPlanReq) -> dict[str, Any]:
    """Planeja as cenas de um trecho sem renderizar (lista editavel antes do render)."""
    _404(media.get_meta, req.media_id)
    tr = captions.load_transcript(req.media_id)
    if not tr:
        raise HTTPException(409, "Transcreva o video primeiro (gere os cortes uma vez).")
    if req.end - req.start < 1:
        raise HTTPException(400, "O trecho precisa ter pelo menos 1 segundo.")
    tpl = templates.get(req.template) if req.template else None
    cap = {**((tpl or {}).get("caption") or {}), **{k: v for k, v in (req.style or {}).items() if v is not None}}
    th = theme.from_template({**(tpl or {}), "caption": cap})
    words = words_in_range(tr, req.start, req.end)
    tl = scene_planner.plan(words, req.end - req.start, req.intensity, theme=th, title=req.title)
    if req.scenes:
        tl = scene_planner.apply_edits(tl, req.scenes, words)
    return {"timeline": tl, "scenes": scene_planner.summary(tl)}


# ------------------------------------------------------------------ auto-editor

class AutoEditReq(BaseModel):
    media_id: str
    options: dict[str, Any] = Field(default_factory=dict)
    model: str | None = None


@app.post("/api/autoedit/run")
def autoedit_run(req: AutoEditReq) -> dict[str, Any]:
    _404(media.get_meta, req.media_id)
    return worker.submit("autoedit", req.model_dump())


# ------------------------------------------------------------------ area YouTube

def broll_info() -> dict[str, Any]:
    from .modules.autoedit import broll

    items = broll.library()
    return {"broll": {"topics": broll.topics_public(), "library": len(items),
                      "library_videos": sum(1 for i in items if i["video"]),
                      "folder": str(config.BROLL_DIR), "pexels": bool(config.PEXELS_API_KEY),
                      "local_ai": local_ai.status()}}


@app.get("/api/broll")
def broll_options() -> dict[str, Any]:
    return broll_info()["broll"]


@app.get("/api/youtube/options")
def youtube_options(request: Request) -> dict[str, Any]:
    from .modules.voice import profiles as voice_profiles

    owner = auth.owner(request)
    return {**yt_styles.public(), "sfx": sfx.list_sfx(), "music": yt.list_music(), **broll_info(),
            "tts_voices": voice_api.voice_options(owner),
            "tts_default": voice_profiles.get_settings(owner)["default_voice"]}


class YoutubeEditReq(BaseModel):
    media_id: str
    style: str = "auto"
    voice: str | None = None
    title: str = ""
    title_card: bool = True
    options: dict[str, Any] = Field(default_factory=dict)      # ajustes finos (mesmo formato do Auto-Editor)
    sfx: dict[str, Any] = Field(default_factory=dict)          # enabled, density, volume
    music: dict[str, Any] = Field(default_factory=dict)        # enabled, file, volume, duck
    narration: dict[str, Any] = Field(default_factory=dict)    # enabled, text, voice, rate, at
    broll: dict[str, Any] = Field(default_factory=dict)        # enabled, density, mode, online, sfx, motion
    thumbnail: dict[str, Any] = Field(default_factory=dict)    # enabled, texts, accent, font
    model: str | None = None


@app.post("/api/youtube/edit")
def youtube_edit(req: YoutubeEditReq, request: Request) -> dict[str, Any]:
    _404(media.get_meta, req.media_id)
    req.narration["owner"] = auth.owner(request)  # para usar a voz padrao / voz clonada desse usuario
    if req.style != "auto" and req.style not in yt_styles.STYLES:
        raise HTTPException(400, "Estilo desconhecido")
    return worker.submit("youtube_edit", req.model_dump())


class ThumbReq(BaseModel):
    media_id: str | None = None
    video: str | None = None        # /files/... de um resultado
    title: str = ""
    texts: list[str] = Field(default_factory=list)
    accent: str | None = None
    font: str | None = None
    at: float | None = None         # segundo exato do quadro (opcional)


@app.post("/api/youtube/thumbnail")
def youtube_thumbnail(req: ThumbReq) -> dict[str, Any]:
    if req.video:
        req.video = req.video[req.video.find("/files/"):] if "/files/" in req.video else req.video
    elif req.media_id:
        _404(media.get_meta, req.media_id)
    else:
        raise HTTPException(400, "Escolha um video")
    return worker.submit("thumbnail", req.model_dump())


class NarrationReq(BaseModel):
    text: str = Field(min_length=1, max_length=3000)
    voice: str | None = None
    rate: int = Field(0, ge=-50, le=50)
    pitch: int = Field(0, ge=-30, le=30)


@app.post("/api/youtube/narration")
def youtube_narration(req: NarrationReq, request: Request) -> dict[str, Any]:
    return worker.submit("narration", {**req.model_dump(), "owner": auth.owner(request)})


# ------------------------------------------------------------------ area Redes Sociais

@app.get("/api/social/networks")
def social_networks() -> dict[str, Any]:
    return social.public()


class SocialReq(ClipsReq):
    networks: list[str] = Field(default_factory=lambda: ["tiktok", "instagram", "youtube"])


@app.post("/api/social/run")
def social_run(req: SocialReq, request: Request) -> dict[str, Any]:
    req.n_clips = min(req.n_clips, int(auth.features(request)["max_clips"]))
    if not req.media_id and not req.url:
        raise HTTPException(400, "Envie um video ou cole um link.")
    return worker.submit("social_pack", req.model_dump())


class PublishReq(BaseModel):
    account_id: str
    video: str
    meta: dict[str, Any] = Field(default_factory=dict)   # title, description, tags, privacy, kind, thumbnail, publish_at


@app.post("/api/publish")
def publish(req: PublishReq, request: Request) -> dict[str, Any]:
    if not auth.features(request).get("publish"):
        raise HTTPException(403, "Sua conta nao pode publicar")
    owner = auth.owner(request)
    try:
        acc = accounts.get_account(owner, req.account_id)
    except accounts.AccountError as e:
        raise HTTPException(404, str(e)) from e
    if acc["platform"] not in _publish.PUBLISHERS:
        raise HTTPException(400, "Essa rede ainda nao aceita publicacao direta: baixe o video e poste pelo app.")
    video = req.video[req.video.find("/files/"):] if "/files/" in req.video else req.video
    meta = dict(req.meta)
    if meta.get("thumbnail") and "/files/" in meta["thumbnail"]:
        meta["thumbnail"] = meta["thumbnail"][meta["thumbnail"].find("/files/"):]
    try:
        _publish.local_file(video)
    except _publish.PublishError as e:
        raise HTTPException(404, str(e)) from e
    return worker.submit("publish", {"owner": owner, "account_id": req.account_id, "video": video, "meta": meta,
                                     "platform": acc["platform"], "account": acc["name"]})


@app.get("/api/admin/overview")
def admin_overview(request: Request) -> dict[str, Any]:
    """Painel da conta admin: quem entrou neste PC, contas vinculadas e uso."""
    auth.require_admin(request)
    import json as _json
    import time as _time

    rows = db.fetchall("SELECT user_id, profile, created_at, expires_at FROM sessions ORDER BY created_at DESC")
    users: dict[str, dict[str, Any]] = {}
    for r in rows:
        p = _json.loads(r["profile"])
        u = users.setdefault(r["user_id"], {"id": r["user_id"], "name": p.get("name"), "email": p.get("email"),
                                            "phone": p.get("phone"), "provider": p.get("provider"),
                                            "role": p.get("role", "user"), "last_login": r["created_at"],
                                            "active_sessions": 0})
        if r["expires_at"] > _time.time():
            u["active_sessions"] += 1
    accs = db.fetchall("SELECT owner, platform, name FROM social_accounts")
    for u in users.values():
        u["accounts"] = [f"{a['platform']}: {a['name']}" for a in accs if a["owner"] == u["id"]]
    jobs = db.list_jobs(500)
    by_kind: dict[str, int] = {}
    for j in jobs:
        by_kind[j["kind"]] = by_kind.get(j["kind"], 0) + 1
    return {"users": list(users.values()), "jobs_by_kind": by_kind, "jobs_total": len(jobs),
            "login_enabled": config.AUTH_ENABLED, "admins_configured": len(config.ADMIN_EMAILS),
            "roles": auth.ROLE_FEATURES}


@app.post("/api/admin/sessions/{user_id}/revoke")
def admin_revoke(user_id: str, request: Request) -> dict[str, bool]:
    """Derruba as sessoes de um usuario neste PC."""
    auth.require_admin(request)
    db.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
    return {"ok": True}


app.include_router(auth.router)
app.include_router(accounts.router)
app.include_router(cloud.router)
app.include_router(voice_api.router)
app.include_router(t2v_api.router)


# ------------------------------------------------------------------ arquivos + frontend

@app.get("/files/{path:path}")
def files(path: str) -> FileResponse:
    target = (config.DATA_DIR / path).resolve()
    # amostras de voz clonada nunca saem por /files (so pela rota do dono em /api/voice)
    if (config.DATA_DIR / "voices") in target.parents:
        raise HTTPException(404, "Arquivo nao encontrado")
    if config.DATA_DIR not in target.parents or not target.is_file():
        raise HTTPException(404, "Arquivo nao encontrado")
    return FileResponse(target)


app.mount("/fonts", StaticFiles(directory=config.FONTS_DIR), name="fonts")

if config.FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=config.FRONTEND_DIST, html=True), name="frontend")


def run() -> None:
    import uvicorn

    print(f"\n  ClipForge rodando em http://127.0.0.1:{config.PORT}\n")
    if lan.enabled() and not config.CLOUD:
        i = lan.info()
        print(f"  MODO CELULAR ligado. No celular (mesmo Wi-Fi), abra: http://{i['ip']}:{config.PORT}")
        print(f"  Codigo de acesso: {i['key']}   (ou leia o QR code no Painel do ClipForge)\n")
    uvicorn.run(app, host=config.HOST, port=config.PORT, log_level="info")


if __name__ == "__main__":
    run()
