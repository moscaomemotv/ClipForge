"""Rotas da area Voz (/api/voice/...)."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ... import auth, config, worker
from ...core import media
from . import clone_runner, engines, profiles, studio
from .engines import VoiceError, split_ref

router = APIRouter(prefix="/api/voice", tags=["voice"])
MAX_SAMPLE_BYTES = 60 * 1024 * 1024


def _who(request: Request) -> dict[str, Any]:
    u = auth.current_user(request) if config.AUTH_ENABLED else None
    return {"email": (u or {}).get("email"), "ip": request.client.host if request.client else None,
            "user_agent": request.headers.get("user-agent")}


def _check_voice(owner: str, ref: str | None) -> None:
    if not ref:
        return
    eng, vid = split_ref(ref)
    try:
        if eng == "clone":
            profiles.get_profile(owner, vid)
        elif eng == "piper" and vid not in engines.PIPER_VOICES:
            raise VoiceError("Voz desconhecida")
        elif eng == "edge" and vid not in engines.EDGE_VOICES:
            raise VoiceError("Voz desconhecida")
        elif eng not in ("clone", "piper", "edge"):
            raise VoiceError("Voz desconhecida")
    except VoiceError as e:
        raise HTTPException(400, str(e)) from e


def voice_options(owner: str) -> dict[str, str]:
    """{ref: rotulo} de todas as vozes que esse usuario pode usar (para os seletores de outras paginas)."""
    out = {p["ref"]: f"{p['name']} (sua voz clonada)" for p in profiles.list_profiles(owner)}
    for v in engines.catalog():
        out[v["id"]] = f"{v['label']} ({v['gender']}, {'local' if v['offline'] else 'online'})"
    return out


@router.get("/catalog")
def catalog(request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    return {"voices": engines.catalog(), "profiles": profiles.list_profiles(owner),
            "settings": profiles.get_settings(owner), "clone": clone_runner.status(),
            "consent": {"texts": profiles.CONSENT_TEXT, "rules": profiles.CONSENT_RULES,
                        "min_seconds": profiles.MIN_SAMPLE, "max_seconds": profiles.MAX_SAMPLE},
            "preview_text": studio.PREVIEW_TEXT, "max_text": studio.MAX_TEXT}


class SettingsReq(BaseModel):
    default_voice: str | None = None
    rate: int | None = Field(None, ge=-50, le=50)
    pitch: float | None = Field(None, ge=-12, le=12)
    exaggeration: float | None = Field(None, ge=0.25, le=1.5)


@router.put("/settings")
def put_settings(req: SettingsReq, request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    _check_voice(owner, req.default_voice)
    try:
        return profiles.save_settings(owner, req.model_dump())
    except VoiceError as e:
        raise HTTPException(400, str(e)) from e


class PreviewReq(BaseModel):
    voice: str
    text: str | None = Field(None, max_length=400)
    rate: int = Field(0, ge=-50, le=50)
    pitch: float = Field(0, ge=-12, le=12)
    exaggeration: float = Field(0.5, ge=0.25, le=1.5)


@router.post("/preview")
def preview(req: PreviewReq, request: Request) -> dict[str, Any]:
    """Previa curta. Vozes Piper/Edge respondem na hora; a voz clonada vai para a fila (leva ~30 s na CPU)."""
    owner = auth.owner(request)
    _check_voice(owner, req.voice)
    eng, _ = split_ref(req.voice)
    params = {**req.model_dump(), "owner": owner}
    if eng == "clone" or (eng == "piper" and not engines.piper_downloaded(split_ref(req.voice)[1])):
        return {"job": worker.submit("voice_preview", params)}
    d = Path(tempfile.mkdtemp(prefix="previa_", dir=media.output_dir("voz", "previas")))
    try:
        res = studio.synthesize(req.text or studio.PREVIEW_TEXT, d / "previa.mp3", req.voice, owner, req.rate,
                                req.pitch, req.exaggeration)
    except VoiceError as e:
        shutil.rmtree(d, ignore_errors=True)
        raise HTTPException(400, str(e)) from e
    return {"audio": media.file_url(res["path"]), "seconds": res["seconds"]}


class TtsReq(BaseModel):
    text: str = Field(min_length=1, max_length=studio.MAX_TEXT)
    voice: str | None = None
    script: bool = False
    speakers: dict[str, str] = Field(default_factory=dict)
    rate: int = Field(0, ge=-50, le=50)
    pitch: float = Field(0, ge=-12, le=12)
    exaggeration: float = Field(0.5, ge=0.25, le=1.5)
    format: str = "mp3"
    name: str = ""
    media_id: str | None = None
    apply: dict[str, Any] = Field(default_factory=dict)   # mode: mix|replace, at, original_volume


@router.post("/tts")
def tts(req: TtsReq, request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    _check_voice(owner, req.voice)
    for ref in req.speakers.values():
        _check_voice(owner, ref)
    if req.media_id:
        try:
            media.get_meta(req.media_id)
        except (FileNotFoundError, ValueError) as e:
            raise HTTPException(404, "Vídeo não encontrado") from e
    return worker.submit("voice_tts", {**req.model_dump(), "owner": owner})


# ------------------------------------------------------------------ clonagem

@router.post("/clone/install")
def clone_install() -> dict[str, Any]:
    return worker.submit("voice_clone_install", {})


@router.post("/profiles")
async def create_profile(request: Request, file: UploadFile = File(...), name: str = Form(""),
                         consent_kind: str = Form(...), speaker_name: str = Form(...),
                         consent_accepted: bool = Form(False)) -> dict[str, Any]:
    owner = auth.owner(request)
    suffix = Path(file.filename or "amostra.webm").suffix[:8] or ".webm"
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td) / f"amostra{suffix}"
        size = 0
        with open(tmp, "wb") as f:
            while chunk := await file.read(1 << 20):
                size += len(chunk)
                if size > MAX_SAMPLE_BYTES:
                    raise HTTPException(413, "Arquivo grande demais para amostra (máx. 60 MB). Envie só 10 a 30 s de fala.")
                f.write(chunk)
        try:
            return profiles.create_profile(owner, tmp, name, consent_kind, speaker_name, consent_accepted, _who(request))
        except VoiceError as e:
            raise HTTPException(400, str(e)) from e


@router.get("/profiles/{voice_id}/sample")
def profile_sample(voice_id: str, request: Request) -> FileResponse:
    try:
        return FileResponse(profiles.sample_path(auth.owner(request), voice_id), media_type="audio/wav")
    except VoiceError as e:
        raise HTTPException(404, str(e)) from e


@router.get("/profiles/{voice_id}/consent")
def profile_consent(voice_id: str, request: Request) -> dict[str, Any]:
    try:
        return profiles.consent_record(auth.owner(request), voice_id)
    except VoiceError as e:
        raise HTTPException(404, str(e)) from e


@router.delete("/profiles/{voice_id}")
def delete_profile(voice_id: str, request: Request) -> dict[str, bool]:
    try:
        profiles.delete_profile(auth.owner(request), voice_id, _who(request))
    except VoiceError as e:
        raise HTTPException(404, str(e)) from e
    return {"ok": True}
