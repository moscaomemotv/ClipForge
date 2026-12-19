"""Biblioteca de midias: cada video enviado ganha uma pasta data/media/<id>/."""
from __future__ import annotations

import json
import shutil
import time
import uuid
from pathlib import Path
from typing import Any, BinaryIO

from ..config import DATA_DIR, MEDIA_DIR, OUTPUT_DIR
from . import ffmpeg

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".mts", ".3gp"}


def media_dir(media_id: str) -> Path:
    if not media_id.isalnum():
        raise ValueError("media_id invalido")
    return MEDIA_DIR / media_id


def new_media_id() -> str:
    return uuid.uuid4().hex[:12]


def _write_meta(media_id: str, meta: dict[str, Any]) -> None:
    (media_dir(media_id) / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                                    encoding="utf-8")


def register_file(src: Path, original_name: str, media_id: str | None = None,
                  move: bool = True, source_url: str | None = None) -> dict[str, Any]:
    media_id = media_id or new_media_id()
    d = media_dir(media_id)
    d.mkdir(parents=True, exist_ok=True)
    ext = src.suffix.lower() if src.suffix.lower() in VIDEO_EXTS else ".mp4"
    dst = d / f"source{ext}"
    if src.resolve() != dst.resolve():
        (shutil.move if move else shutil.copy2)(str(src), str(dst))
    info = ffmpeg.probe(dst)
    if not info.get("has_video"):
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError("O arquivo nao tem faixa de video.")
    ffmpeg.thumbnail(dst, d / "thumb.jpg", at=min(1.0, info["duration"] / 2))
    meta = {"id": media_id, "name": original_name, "file": dst.name, "created_at": time.time(),
            "source_url": source_url, **info}
    _write_meta(media_id, meta)
    return public_meta(meta)


def save_upload(fileobj: BinaryIO, filename: str) -> dict[str, Any]:
    media_id = new_media_id()
    d = media_dir(media_id)
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower()
    if ext not in VIDEO_EXTS:
        shutil.rmtree(d, ignore_errors=True)
        raise ValueError(f"Formato nao suportado: {ext or 'sem extensao'}")
    tmp = d / f"upload{ext}"
    with tmp.open("wb") as out:
        shutil.copyfileobj(fileobj, out, length=8 * 1024 * 1024)
    try:
        return register_file(tmp, filename, media_id=media_id)
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise


def get_meta(media_id: str) -> dict[str, Any]:
    p = media_dir(media_id) / "meta.json"
    if not p.exists():
        raise FileNotFoundError("Midia nao encontrada")
    return json.loads(p.read_text(encoding="utf-8"))


def source_path(media_id: str) -> Path:
    return media_dir(media_id) / get_meta(media_id)["file"]


def public_meta(meta: dict[str, Any]) -> dict[str, Any]:
    mid = meta["id"]
    d = media_dir(mid)
    return {
        **{k: v for k, v in meta.items() if k != "file"},
        "url": file_url(d / meta["file"]),
        "thumb": file_url(d / "thumb.jpg") if (d / "thumb.jpg").exists() else None,
        "has_transcript": (d / "transcript.json").exists(),
    }


def list_media() -> list[dict[str, Any]]:
    items = []
    for d in MEDIA_DIR.iterdir():
        if (d / "meta.json").exists():
            try:
                items.append(public_meta(json.loads((d / "meta.json").read_text(encoding="utf-8"))))
            except (json.JSONDecodeError, KeyError):
                continue
    return sorted(items, key=lambda m: m.get("created_at", 0), reverse=True)


def delete_media(media_id: str) -> None:
    shutil.rmtree(media_dir(media_id), ignore_errors=True)


def output_dir(kind: str, job_id: str) -> Path:
    d = OUTPUT_DIR / kind / job_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def file_url(path: Path) -> str:
    rel = Path(path).resolve().relative_to(DATA_DIR).as_posix()
    return f"/files/{rel}"
