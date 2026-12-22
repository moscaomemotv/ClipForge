"""Rotas do Texto para Video (/api/t2v/...)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ... import auth, worker
from ...core import ffmpeg, local_ai, music, templates
from ..voice import api as voice_api
from ..voice import profiles
from ..youtube import pipeline as ytp
from . import ai_image, images, planner, project, render, writer

router = APIRouter(prefix="/api/t2v", tags=["texto-para-video"])


def _load(pid: str, request: Request) -> dict[str, Any]:
    try:
        return project.load(pid, auth.owner(request))
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(404, str(e)) from e


@router.get("/options")
def options(request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    voice = profiles.get_settings(owner)["default_voice"]
    if voice == profiles.DEFAULT_VOICE:      # ninguem escolheu: a voz neural online e bem mais natural para narrar
        voice = "edge:pt-BR-AntonioNeural"
    return {
        "voices": voice_api.voice_options(owner),
        "default_voice": voice,
        "templates": [{"id": t["id"], "name": t["name"], "niche": t["niche"], "accent": t["accent"],
                       "font": t["caption"].get("font"), "description": t["description"],
                       "dark_grid": any(layer.get("type") == "darkGrid" for layer in t["layers"])}
                      for t in templates.load_all()],
        "images": images.status(), "ai": ai_image.status(),
        "local_ai": local_ai.status(),
        "tones": {k: {"label": v["label"], "music": v["music"], "style": v["style"]} for k, v in writer.TONES.items()},
        "styles": {k: v["label"] for k, v in writer.STYLES.items()},
        "lengths": {str(k): v for k, v in writer.LENGTHS.items()},
        "moods": music.MOODS,
        "music": [m for m in ytp.list_music() if "clipforge-" not in m],
        "types": {"hook": "Gancho", "list": "Lista numerada", "compare": "Comparação", "negation": "Negação (risco)",
                  "keyword": "Palavra/número grande", "image": "Só imagem", "clean": "Limpa (só legenda)"},
        "kenburns": {"in": "Zoom in", "out": "Zoom out", "left": "Pan para a esquerda", "right": "Pan para a direita",
                     "up": "Pan para cima", "down": "Pan para baixo"},
        "transitions": {"auto": "Automática", "fade": "Fade", "dissolve": "Dissolver", "smoothleft": "Deslizar ←",
                        "smoothright": "Deslizar →", "smoothup": "Deslizar ↑", "slideleft": "Empurrar ←",
                        "slideup": "Empurrar ↑", "circleopen": "Círculo", "fadeblack": "Fade preto",
                        "wipeleft": "Cortina", "none": "Corte seco"},
        "intensities": list(planner.INTENSITIES),
        "formats": list(render.FORMATS),
    }


class PlanReq(BaseModel):
    text: str = Field("", max_length=project.MAX_SCRIPT)
    input_kind: str = "script"                 # script | idea
    title: str = ""
    format: str = "9:16"
    template: str | None = None
    intensity: str = "equilibrada"
    voice: dict[str, Any] = {}
    audio_id: str | None = None                # audio proprio (enviado em /audio)
    images: dict[str, Any] = {}
    music: dict[str, Any] = {}
    sfx: dict[str, Any] = {}
    caption: dict[str, Any] | None = None
    model: str | None = None
    tone: str | None = None                    # clima do video (writer.TONES)
    seconds: int = Field(60, ge=15, le=300)    # duracao do roteiro escrito pela IA
    auto: bool = False                         # True = vai direto ate o video pronto


class ScriptReq(BaseModel):
    text: str = Field(max_length=2000)
    tone: str = "dark"
    seconds: int = Field(60, ge=15, le=300)


@router.post("/script")
def script(req: ScriptReq) -> dict[str, Any]:
    if len(req.text.split()) < 2:
        raise HTTPException(400, "Descreva a ideia do vídeo em uma frase.")
    return worker.submit("t2v_script", req.model_dump())


@router.post("/plan")
def plan(req: PlanReq, request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    if req.voice.get("ref"):
        voice_api._check_voice(owner, req.voice["ref"])
    if not req.audio_id and len(req.text.split()) < 3:
        raise HTTPException(400, "Escreva o roteiro (ou a ideia) do vídeo.")
    return worker.submit("t2v_auto" if req.auto else "t2v_plan", {**req.model_dump(), "owner": owner})


@router.post("/audio")
def upload_audio(file: UploadFile = File(...)) -> dict[str, Any]:
    try:
        return project.save_audio_upload(file.file, file.filename or "narracao.mp3")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@router.get("/projects")
def projects(request: Request) -> list[dict[str, Any]]:
    return project.list_projects(auth.owner(request))


@router.get("/projects/{pid}")
def get_project(pid: str, request: Request) -> dict[str, Any]:
    return project.public(_load(pid, request))


@router.put("/projects/{pid}")
def put_project(pid: str, body: dict[str, Any], request: Request) -> dict[str, Any]:
    p = _load(pid, request)
    if isinstance(body.get("voice"), dict) and body["voice"].get("ref"):
        voice_api._check_voice(p.get("owner", "local"), body["voice"]["ref"])
    return project.public(project.save(project.apply_edits(p, body)))


@router.delete("/projects/{pid}")
def delete_project(pid: str, request: Request) -> dict[str, bool]:
    import shutil

    _load(pid, request)
    shutil.rmtree(project.project_dir(pid), ignore_errors=True)
    return {"ok": True}


@router.post("/projects/{pid}/narrate")
def narrate(pid: str, request: Request) -> dict[str, Any]:
    p = _load(pid, request)
    return worker.submit("t2v_narrate", {"project_id": p["id"], "owner": p.get("owner", "local")})


@router.post("/projects/{pid}/render")
def render_project(pid: str, request: Request) -> dict[str, Any]:
    p = _load(pid, request)
    if not any(s.get("enabled", True) and s.get("text") for s in p["scenes"]):
        raise HTTPException(400, "O storyboard não tem nenhuma cena ativa com texto.")
    return worker.submit("t2v_render", {"project_id": p["id"], "owner": p.get("owner", "local")})


@router.get("/search")
def search(q: str, provider: str = "auto", format: str = "9:16", q_en: str = "") -> dict[str, Any]:
    q = q.strip()[:80]
    if not q:
        raise HTTPException(400, "Escreva o que buscar")
    return {"results": images.search(q, provider, format != "16:9", q_en.strip()[:80]), "status": images.status()}


class PickReq(BaseModel):
    candidate: dict[str, Any] | None = None
    provider: str | None = None              # "icon" (cartao do tema) ou "ai" (gerar por IA)
    prompt: str | None = None


def _scene(p: dict[str, Any], sid: str) -> tuple[int, dict[str, Any]]:
    for i, s in enumerate(p["scenes"]):
        if s["id"] == sid:
            return i, s
    raise HTTPException(404, "Cena não encontrada")


@router.post("/projects/{pid}/scenes/{sid}/image")
def pick_image(pid: str, sid: str, req: PickReq, request: Request) -> dict[str, Any]:
    p = _load(pid, request)
    _, sc = _scene(p, sid)
    d = project.project_dir(pid) / "images"
    w, h = render.FORMATS[p["format"]]
    if req.candidate:
        img = images.fetch(req.candidate, d)
        if not img:
            raise HTTPException(400, "Não consegui baixar essa imagem (sem internet?). Tente outra.")
        img["ref"] = f"{req.candidate.get('provider')}:{req.candidate.get('id')}"
    elif req.provider in ("icon", "ai"):
        if req.provider == "ai":
            if not ai_image.status()["enabled"]:
                raise HTTPException(400, "Conector de IA de imagem não configurado (veja o .env: CLIPFORGE_IMAGE_AI).")
            if req.prompt:
                sc["prompt"] = req.prompt[:400]
        img = images.auto_pick(sc, req.provider, p["theme"], d, w, h, set())
        if req.provider == "ai" and img.get("source") != "ai":
            raise HTTPException(502, "A IA de imagem não respondeu. Tente de novo ou escolha outra imagem.")
    else:
        raise HTTPException(400, "Escolha uma imagem")
    sc["image"] = img
    project.save(p)
    return project.public(p)


class DrawReq(BaseModel):
    prompt: str | None = Field(None, max_length=400)


@router.post("/projects/{pid}/scenes/{sid}/draw")
def draw(pid: str, sid: str, req: DrawReq, request: Request) -> dict[str, Any]:
    """Figura nova pela IA local (fila: leva alguns segundos)."""
    p = _load(pid, request)
    _scene(p, sid)
    why = local_ai.problem("image")
    if why:
        raise HTTPException(400, why)
    return worker.submit("t2v_draw", {"project_id": p["id"], "scene_id": sid, "prompt": req.prompt,
                                      "owner": p.get("owner", "local")})


@router.post("/projects/{pid}/scenes/{sid}/upload")
def upload_image(pid: str, sid: str, request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    p = _load(pid, request)
    _, sc = _scene(p, sid)
    try:
        sc["image"] = images.save_upload(file.file, file.filename or "imagem.jpg", project.project_dir(pid) / "images")
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    project.save(p)
    return project.public(p)


@router.get("/local")
def local_thumb(id: str) -> FileResponse:
    """Miniatura de um arquivo das pastas locais de midia (so dentro delas)."""
    p = images.local_path(id)
    if not p:
        raise HTTPException(404, "Arquivo não encontrado")
    if p.suffix.lower() in images.VIDEO_EXTS:
        from ... import config

        cache = config.DATA_DIR / "t2v" / "_thumbs"
        cache.mkdir(parents=True, exist_ok=True)
        th = cache / (images._name("local", str(p), ".jpg"))
        if not th.exists():
            ffmpeg.thumbnail(p, th, at=0.5, width=360)
        if not th.exists():
            raise HTTPException(404, "Sem miniatura")
        return FileResponse(th)
    return FileResponse(p)
