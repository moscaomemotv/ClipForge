"""Historico na nuvem (Supabase) feito pelo backend, em nome do usuario logado.

O navegador nao guarda token do Supabase: o backend usa o access token da sessao (cifrado no
SQLite) e o Postgres aplica o RLS (cada usuario so ve as proprias linhas e a propria pasta do bucket).
"""
from __future__ import annotations

from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from . import auth, config
from .publish import PublishError, local_file

router = APIRouter(prefix="/api/cloud", tags=["cloud"])
MODULES = {"clips", "captions", "autoedit", "youtube", "social"}


def _need() -> None:
    if not config.AUTH_ENABLED:
        raise HTTPException(400, "Nuvem desligada: configure o Supabase no .env e entre na sua conta")


def _rest(request: Request, method: str, path: str, **kw: Any) -> Any:
    _need()
    tok = auth.access_token(request)
    headers = {"apikey": config.SUPABASE_ANON_KEY, "Authorization": f"Bearer {tok}", **kw.pop("headers", {})}
    try:
        r = httpx.request(method, f"{config.SUPABASE_URL}{path}", headers=headers, timeout=kw.pop("timeout", 30), **kw)
    except httpx.HTTPError as e:
        raise HTTPException(502, f"Sem conexao com o Supabase: {e}") from e
    if r.status_code >= 400:
        try:
            msg = r.json().get("message") or r.json().get("error") or r.text
        except ValueError:
            msg = r.text
        raise HTTPException(r.status_code if r.status_code < 500 else 502, str(msg)[:300])
    return r.json() if r.content else None


def _files_path(url: str | None) -> str | None:
    if not url:
        return None
    i = url.find("/files/")
    return url[i:] if i >= 0 else None


class RenderIn(BaseModel):
    module: str
    title: str = Field(max_length=300)
    source_name: str | None = None
    duration: float | None = None
    score: float | None = None
    local_url: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


@router.get("/renders")
def list_renders(request: Request) -> list[dict[str, Any]]:
    return _rest(request, "GET", "/rest/v1/renders", params={"select": "*", "order": "created_at.desc", "limit": "200"})


@router.post("/renders")
def add_render(body: RenderIn, request: Request) -> dict[str, Any]:
    if body.module not in MODULES:
        raise HTTPException(400, "Modulo invalido")
    row = body.model_dump()
    row["local_url"] = _files_path(row["local_url"])
    res = _rest(request, "POST", "/rest/v1/renders", json=row, headers={"Prefer": "return=representation"})
    return res[0] if isinstance(res, list) and res else {}


def _get(request: Request, rid: str) -> dict[str, Any]:
    rows = _rest(request, "GET", "/rest/v1/renders", params={"select": "*", "id": f"eq.{rid}"})
    if not rows:
        raise HTTPException(404, "Item nao encontrado")
    return rows[0]


@router.delete("/renders/{rid}")
def delete_render(rid: str, request: Request) -> dict[str, bool]:
    r = _get(request, rid)
    if r.get("storage_path"):
        _rest(request, "DELETE", "/storage/v1/object/renders", json={"prefixes": [r["storage_path"]]})
    _rest(request, "DELETE", "/rest/v1/renders", params={"id": f"eq.{rid}"})
    return {"ok": True}


@router.post("/renders/{rid}/upload")
def upload_render(rid: str, request: Request) -> dict[str, Any]:
    r = _get(request, rid)
    try:
        f = local_file(_files_path(r.get("local_url")))
    except PublishError as e:
        raise HTTPException(404, "O arquivo nao esta mais no seu PC") from e
    path = f"{r['user_id']}/{rid}.mp4"
    with f.open("rb") as fh:
        _rest(request, "POST", f"/storage/v1/object/renders/{path}", content=fh.read(), timeout=600,
              headers={"Content-Type": "video/mp4", "x-upsert": "true"})
    _rest(request, "PATCH", "/rest/v1/renders", params={"id": f"eq.{rid}"}, json={"storage_path": path})
    return {"storage_path": path}


@router.post("/renders/{rid}/link")
def signed_link(rid: str, request: Request) -> dict[str, str]:
    r = _get(request, rid)
    if not r.get("storage_path"):
        raise HTTPException(400, "Esse item ainda nao foi enviado para a nuvem")
    res = _rest(request, "POST", f"/storage/v1/object/sign/renders/{r['storage_path']}", json={"expiresIn": 7 * 86400})
    signed = res.get("signedURL") or res.get("signedUrl") or ""
    return {"url": f"{config.SUPABASE_URL}/storage/v1{signed}" if signed.startswith("/") else signed}
