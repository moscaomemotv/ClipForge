"""Publicacao nas redes (roda na fila de jobs, o upload sai direto do seu PC).

- YouTube: upload resumivel (videos.insert) + thumbnail (thumbnails.set) + agendamento (publishAt).
  Projetos de API nao verificados pelo Google: os videos ficam PRIVADOS ate a auditoria do app.
- Instagram: Reels com upload resumivel (rupload.facebook.com), via Facebook Login for Business.
- TikTok: Content Posting API (Direct Post). App sem auditoria so publica como "Somente eu";
  se a postagem direta for recusada, o video vai para a caixa de entrada (rascunho) do TikTok.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import httpx

from . import accounts, config
from .worker import JobContext, register

CHUNK = 8 * 1024 * 1024


class PublishError(RuntimeError):
    pass


def local_file(url: str | None) -> Path:
    if not url or not url.startswith("/files/"):
        raise PublishError("Arquivo invalido")
    p = (config.DATA_DIR / url.split("?")[0].removeprefix("/files/")).resolve()
    if config.DATA_DIR not in p.parents or not p.is_file():
        raise PublishError("Arquivo nao encontrado no PC")
    return p


def _ok(r: httpx.Response) -> dict[str, Any]:
    try:
        data = r.json() if r.content else {}
    except ValueError:
        data = {}
    if r.status_code >= 400:
        err = data.get("error") if isinstance(data, dict) else None
        msg = (err.get("message") if isinstance(err, dict) else err) or r.text[:300] or f"HTTP {r.status_code}"
        raise PublishError(str(msg))
    if isinstance(data, dict) and isinstance(data.get("error"), dict) and data["error"].get("code") not in (None, "ok"):
        raise PublishError(data["error"].get("message") or data["error"].get("code"))
    return data


# ------------------------------------------------------------------ YouTube

def youtube_upload(acc: dict[str, Any], video: Path, meta: dict[str, Any], progress) -> dict[str, Any]:
    token = accounts.fresh_token(acc)
    short = meta.get("kind") == "short"
    title = (meta.get("title") or video.stem)[:100]
    desc = meta.get("description") or ""
    if short and "#shorts" not in (title + desc).lower():
        desc = (desc + "\n\n#Shorts").strip()
    status: dict[str, Any] = {"privacyStatus": meta.get("privacy") or "private",
                              "selfDeclaredMadeForKids": bool(meta.get("made_for_kids", False))}
    if meta.get("publish_at"):   # agendamento: o YouTube exige privado + data ISO 8601 (UTC)
        status.update(privacyStatus="private", publishAt=meta["publish_at"])
    body = {"snippet": {"title": title, "description": desc[:5000],
                        "tags": [t.strip("# ") for t in meta.get("tags", []) if t.strip("# ")][:30],
                        "categoryId": str(meta.get("category") or 22), "defaultLanguage": "pt-BR",
                        "defaultAudioLanguage": "pt-BR"},
            "status": status}
    size = video.stat().st_size
    with httpx.Client(timeout=120) as c:
        r = c.post("https://www.googleapis.com/upload/youtube/v3/videos",
                   params={"uploadType": "resumable", "part": "snippet,status"},
                   headers={"Authorization": f"Bearer {token}", "X-Upload-Content-Type": "video/mp4",
                            "X-Upload-Content-Length": str(size)}, json=body)
        _ok(r)
        url = r.headers.get("location")
        if not url:
            raise PublishError("O YouTube nao devolveu o endereco de upload")
        sent, result = 0, None
        with video.open("rb") as f:
            while sent < size:
                chunk = f.read(CHUNK)
                end = sent + len(chunk) - 1
                rr = c.put(url, content=chunk, headers={"Authorization": f"Bearer {token}",
                                                        "Content-Range": f"bytes {sent}-{end}/{size}"})
                if rr.status_code == 308:
                    rng = rr.headers.get("range")
                    sent = int(rng.split("-")[1]) + 1 if rng else 0
                    f.seek(sent)
                else:
                    result = _ok(rr)
                    sent = size
                progress(min(0.95, sent / size), f"Enviando para o YouTube... {sent * 100 // size}%")
        if not result or not result.get("id"):
            raise PublishError("Upload terminou sem id do video")
        vid = result["id"]
        warn = None
        thumb = meta.get("thumbnail")
        if thumb and not short:
            try:
                img = local_file(thumb)
                _ok(c.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", params={"videoId": vid},
                           headers={"Authorization": f"Bearer {token}",
                                    "Content-Type": "image/png" if img.suffix == ".png" else "image/jpeg"},
                           content=img.read_bytes()))
            except PublishError as e:
                warn = f"Video enviado, mas a thumbnail foi recusada: {e} (o canal precisa estar verificado por telefone)."
    url = f"https://youtube.com/shorts/{vid}" if short else f"https://youtu.be/{vid}"
    return {"platform": "youtube", "id": vid, "url": url, "privacy": status["privacyStatus"], "warning": warn}


# ------------------------------------------------------------------ Instagram (Reels)

def instagram_reel(acc: dict[str, Any], video: Path, meta: dict[str, Any], progress) -> dict[str, Any]:
    token = acc["tokens"]["access_token"]
    ig = acc["account_id"]
    g = accounts._graph
    caption = (meta.get("description") or meta.get("title") or "")[:2200]
    with httpx.Client(timeout=300) as c:
        cont = _ok(c.post(g(f"{ig}/media"), params={"upload_type": "resumable", "media_type": "REELS",
                                                     "caption": caption, "share_to_feed": "true",
                                                     "access_token": token}))
        cid = cont["id"]
        progress(0.1, "Enviando para o Instagram...")
        size = video.stat().st_size
        up_url = cont.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{cid}"
        _ok(c.post(up_url,
                   headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)},
                   content=video.read_bytes()))
        for i in range(60):  # processamento no Instagram (ate ~5 min)
            st = _ok(c.get(g(cid), params={"fields": "status_code,status", "access_token": token}))
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise PublishError(f"O Instagram recusou o video: {st.get('status')}")
            progress(0.3 + 0.6 * i / 60, "Instagram processando o Reels...")
            time.sleep(5)
        else:
            raise PublishError("O Instagram demorou demais para processar. Tente de novo mais tarde.")
        pub = _ok(c.post(g(f"{ig}/media_publish"), params={"creation_id": cid, "access_token": token}))
        link = None
        try:
            link = _ok(c.get(g(pub["id"]), params={"fields": "permalink", "access_token": token})).get("permalink")
        except PublishError:
            pass
    return {"platform": "instagram", "id": pub.get("id"), "url": link, "privacy": "public"}


# ------------------------------------------------------------------ TikTok

def tiktok_post(acc: dict[str, Any], video: Path, meta: dict[str, Any], progress) -> dict[str, Any]:
    token = accounts.fresh_token(acc)
    h = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    size = video.stat().st_size
    if size <= 64 * 1024 * 1024:
        chunk, total = size, 1
    else:
        chunk = 10 * 1024 * 1024
        total = size // chunk
    source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": total}
    mode = "direct"
    with httpx.Client(timeout=300) as c:
        info = _ok(c.post("https://open.tiktokapis.com/v2/post/publish/creator_info/query/", headers=h)).get("data", {})
        options = info.get("privacy_level_options") or ["SELF_ONLY"]
        wanted = meta.get("privacy_tiktok") or ("PUBLIC_TO_EVERYONE" if meta.get("privacy") == "public" else "SELF_ONLY")
        privacy = wanted if wanted in options else ("SELF_ONLY" if "SELF_ONLY" in options else options[0])
        post_info = {"title": (meta.get("description") or meta.get("title") or "")[:2200], "privacy_level": privacy,
                     "disable_comment": False, "disable_duet": False, "disable_stitch": False,
                     "video_cover_timestamp_ms": 1000}
        try:
            init = _ok(c.post("https://open.tiktokapis.com/v2/post/publish/video/init/", headers=h,
                              json={"post_info": post_info, "source_info": source}))
        except PublishError as e:
            if "unaudited" not in str(e).lower() and "scope" not in str(e).lower():
                raise
            mode = "inbox"   # sem auditoria/sem video.publish: manda como rascunho para o app do TikTok
            init = _ok(c.post("https://open.tiktokapis.com/v2/post/publish/inbox/video/init/", headers=h,
                              json={"source_info": source}))
        data = init.get("data") or {}
        up, pid = data.get("upload_url"), data.get("publish_id")
        if not up:
            raise PublishError("O TikTok nao devolveu o endereco de upload")
        with video.open("rb") as f:
            for i in range(total):
                start = i * chunk
                length = chunk if i < total - 1 else size - start
                f.seek(start)
                part = f.read(length)
                _ok(c.put(up, content=part, headers={"Content-Type": "video/mp4", "Content-Length": str(length),
                                                     "Content-Range": f"bytes {start}-{start + length - 1}/{size}"}))
                progress(0.1 + 0.6 * (i + 1) / total, "Enviando para o TikTok...")
        status = "PROCESSING"
        for _ in range(40):
            st = _ok(c.post("https://open.tiktokapis.com/v2/post/publish/status/fetch/", headers=h,
                            json={"publish_id": pid})).get("data", {})
            status = st.get("status", status)
            if status in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
                break
            if status == "FAILED":
                raise PublishError(f"TikTok recusou: {st.get('fail_reason')}")
            time.sleep(4)
    note = ("Enviado para a caixa de entrada do TikTok: abra o app para revisar e publicar."
            if mode == "inbox" else None)
    if mode == "direct" and privacy == "SELF_ONLY":
        note = "Publicado como 'Somente eu' (apps sem auditoria do TikTok so podem publicar privado)."
    return {"platform": "tiktok", "id": pid, "url": None, "privacy": privacy, "status": status, "warning": note}


PUBLISHERS = {"youtube": youtube_upload, "instagram": instagram_reel, "tiktok": tiktok_post}


@register("publish")
def job_publish(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    acc = accounts.get_account(p["owner"], p["account_id"])
    fn = PUBLISHERS.get(acc["platform"])
    if not fn:
        raise PublishError(f"Publicacao direta em {acc['platform']} ainda nao disponivel")
    video = local_file(p["video"])
    ctx.progress(0.02, f"Preparando envio para {acc['name']}...")
    try:
        res = fn(acc, video, p.get("meta") or {}, ctx.progress)
    except httpx.HTTPError as e:
        raise PublishError(f"Falha de rede: {e}") from e
    res["account"] = acc["name"]
    log_path = config.DATA_DIR / "publicacoes.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"t": time.time(), "owner": p["owner"], **res}, ensure_ascii=False) + "\n")
    return res
