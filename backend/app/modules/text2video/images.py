"""Imagens das cenas: pasta local, Pexels, Pixabay, Openverse, icones do tema e IA (conector).

Ordem no modo automatico: pasta local (assets/broll e a pasta de midias do Texto para Video) -> Pexels
(chave gratis em CLIPFORGE_PEXELS_API_KEY) -> Pixabay (chave gratis em CLIPFORGE_PIXABAY_API_KEY) ->
Openverse (sem chave) -> cartao com icone no estilo do template (sempre funciona, offline).
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from ... import config
from ...core import ffmpeg
from ..autoedit import broll
from . import ai_image

IMAGE_EXTS = broll.IMAGE_EXTS
VIDEO_EXTS = broll.VIDEO_EXTS
PROVIDERS = ("auto", "local", "pexels", "pixabay", "openverse", "icon", "ai")
UA = {"User-Agent": "ClipForge/1.0 (editor de video local)"}


def pixabay_key() -> str:
    return os.getenv("CLIPFORGE_PIXABAY_API_KEY", os.getenv("PIXABAY_API_KEY", "")).strip()


def media_dirs() -> list[Path]:
    """Pastas locais de midia: assets/broll + CLIPFORGE_T2V_MEDIA_DIR (opcional) + data/t2v_midias."""
    dirs = [config.BROLL_DIR, config.DATA_DIR / "t2v_midias"]
    extra = os.getenv("CLIPFORGE_T2V_MEDIA_DIR", "").strip()
    if extra:
        dirs.insert(0, Path(extra).expanduser().resolve())
    return [d for d in dirs if d.is_dir()]


def status() -> dict[str, Any]:
    local = sum(len(broll.library(d)) for d in media_dirs())
    return {"local": local, "pexels": bool(config.PEXELS_API_KEY), "pixabay": bool(pixabay_key()),
            "openverse": True, "icon": True, "ai": ai_image.status()["enabled"],
            "media_dirs": [str(d) for d in media_dirs()]}


# ------------------------------------------------------------------ busca (candidatos para o storyboard)

def _local_items() -> list[dict[str, Any]]:
    items = []
    for d in media_dirs():
        for it in broll.library(d):
            it["root"] = d
            items.append(it)
    return items


def local_id(path: Path) -> str | None:
    for i, d in enumerate(media_dirs()):
        try:
            return f"{i}/{path.resolve().relative_to(d.resolve()).as_posix()}"
        except ValueError:
            continue
    return None


def local_path(lid: str) -> Path | None:
    """Id "<pasta>/<caminho>" -> arquivo, sem sair das pastas de midia."""
    idx, _, rel = lid.partition("/")
    dirs = media_dirs()
    if not idx.isdigit() or int(idx) >= len(dirs) or not rel:
        return None
    root = dirs[int(idx)].resolve()
    p = (root / rel).resolve()
    if root not in p.parents or not p.is_file() or p.suffix.lower() not in IMAGE_EXTS | VIDEO_EXTS:
        return None
    return p


def search_local(query: str, limit: int = 12) -> list[dict[str, Any]]:
    terms = {t for t in re.split(r"[^a-z0-9]+", broll.norm(query)) if len(t) > 2}
    scored = []
    for it in _local_items():
        score = sum(3 if tag in terms else 1 for tag in it["tags"] for t in terms if tag == t or tag.startswith(t[:5]))
        scored.append((score, it))
    scored.sort(key=lambda x: -x[0])
    out = []
    for score, it in scored[:limit]:
        if terms and score <= 0 and out:
            break
        lid = local_id(it["path"])
        if lid:
            out.append({"provider": "local", "id": lid, "thumb": f"/api/t2v/local?id={lid}", "url": lid,
                        "kind": "video" if it["video"] else "image", "credit": it["path"].name})
    return out


def search_pexels(query: str, vertical: bool, limit: int = 12) -> list[dict[str, Any]]:
    import httpx

    if not config.PEXELS_API_KEY or not query:
        return []
    r = httpx.get("https://api.pexels.com/v1/search", timeout=10, headers={"Authorization": config.PEXELS_API_KEY},
                  params={"query": query, "orientation": "portrait" if vertical else "landscape", "per_page": limit,
                          "locale": "pt-BR"})
    if r.status_code != 200:
        return []
    return [{"provider": "pexels", "id": str(p["id"]), "thumb": p["src"].get("medium"),
             "url": p["src"].get("large2x") or p["src"].get("original"), "kind": "image",
             "credit": f"Foto de {p.get('photographer', '?')} no Pexels"} for p in r.json().get("photos", [])]


def search_pixabay(query: str, vertical: bool, limit: int = 12) -> list[dict[str, Any]]:
    import httpx

    key = pixabay_key()
    if not key or not query:
        return []
    r = httpx.get("https://pixabay.com/api/", timeout=10,
                  params={"key": key, "q": query[:100], "lang": "pt", "image_type": "photo", "safesearch": "true",
                          "orientation": "vertical" if vertical else "horizontal", "per_page": max(3, limit)})
    if r.status_code != 200:
        return []
    return [{"provider": "pixabay", "id": str(h["id"]), "thumb": h.get("webformatURL"),
             "url": h.get("largeImageURL") or h.get("webformatURL"), "kind": "image",
             "credit": f"Imagem de {h.get('user', '?')} no Pixabay"} for h in r.json().get("hits", [])]


def search_openverse(query: str, vertical: bool, limit: int = 12) -> list[dict[str, Any]]:
    import httpx

    if not query:
        return []
    r = httpx.get("https://api.openverse.org/v1/images/", timeout=10, headers=UA,
                  params={"q": query, "license_type": "commercial", "page_size": limit, "mature": "false",
                          "aspect_ratio": "tall" if vertical else "wide"})
    if r.status_code != 200:
        return []
    res = [x for x in r.json().get("results", []) if x.get("url") and (x.get("width") or 0) >= 700]
    return [{"provider": "openverse", "id": x["id"], "thumb": x.get("thumbnail") or x["url"], "url": x["url"],
             "kind": "image", "credit": f"{x.get('title') or 'imagem'} - {x.get('creator') or '?'} "
                                       f"({str(x.get('license', '')).upper()})"} for x in res]


def search(query: str, provider: str = "auto", vertical: bool = True, query_en: str = "") -> list[dict[str, Any]]:
    """Candidatos para a cena (mostrados no storyboard para trocar a imagem)."""
    fns = {"local": lambda q: search_local(q), "pexels": lambda q: search_pexels(q, vertical),
           "pixabay": lambda q: search_pixabay(q, vertical), "openverse": lambda q: search_openverse(q, vertical)}
    order = [provider] if provider in fns else ["local", "pexels", "pixabay", "openverse"]
    out: list[dict[str, Any]] = []
    for name in order:
        for q in dict.fromkeys([query, query_en] if name == "openverse" and query_en else [query]):
            try:
                out += fns[name](q)
            except Exception:  # noqa: BLE001 - sem internet: segue para a proxima fonte
                pass
        if provider == "auto" and name != "local" and len(out) >= 6:
            break
    seen, uniq = set(), []
    for c in out:
        k = (c["provider"], c["id"])
        if k not in seen:
            seen.add(k)
            uniq.append(c)
    return uniq[:24]


# ------------------------------------------------------------------ baixar / copiar para o projeto

def _name(provider: str, ident: str, ext: str) -> str:
    return f"{provider}_{hashlib.sha1(ident.encode()).hexdigest()[:12]}{ext}"


def fetch(cand: dict[str, Any], dst_dir: Path) -> dict[str, Any] | None:
    """Candidato escolhido -> arquivo dentro do projeto. Devolve o dict de imagem da cena."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    prov = cand.get("provider")
    if prov == "local":
        src = local_path(str(cand.get("url") or cand.get("id") or ""))
        if not src:
            return None
        out = dst_dir / _name("local", str(src), src.suffix.lower())
        if not out.exists():
            shutil.copy2(src, out)
        return {"file": out.name, "kind": "video" if src.suffix.lower() in VIDEO_EXTS else "image",
                "source": "local", "credit": src.name}
    url = str(cand.get("url") or "")
    if prov not in ("pexels", "pixabay", "openverse") or not url.startswith("https://"):
        return None
    out = dst_dir / _name(prov, url, ".jpg")
    if not out.exists():
        got = broll._download(url, out, UA)
        if not got or not valid_image(out):
            out.unlink(missing_ok=True)
            return None
    return {"file": out.name, "kind": "image", "source": prov, "credit": cand.get("credit", "")}


def valid_image(p: Path) -> bool:
    try:
        with Image.open(p) as im:
            im.verify()
        return True
    except Exception:  # noqa: BLE001
        return False


def save_upload(fileobj, filename: str, dst_dir: Path) -> dict[str, Any]:
    ext = Path(filename or "").suffix.lower()
    if ext not in IMAGE_EXTS | VIDEO_EXTS:
        raise ValueError("Envie uma imagem (JPG, PNG, WEBP) ou um vídeo curto (MP4, MOV, WEBM).")
    dst_dir.mkdir(parents=True, exist_ok=True)
    out = dst_dir / f"upload_{hashlib.sha1(os.urandom(8)).hexdigest()[:10]}{ext}"
    with out.open("wb") as f:
        while chunk := fileobj.read(1 << 20):
            f.write(chunk)
            if f.tell() > 200_000_000:
                f.close()
                out.unlink(missing_ok=True)
                raise ValueError("Arquivo muito grande (máx. 200 MB).")
    if ext in IMAGE_EXTS and not valid_image(out):
        out.unlink(missing_ok=True)
        raise ValueError("Imagem inválida.")
    if ext in VIDEO_EXTS:
        try:
            if not ffmpeg.probe(out).get("has_video"):
                raise ValueError
        except Exception as e:  # noqa: BLE001
            out.unlink(missing_ok=True)
            raise ValueError("Vídeo inválido.") from e
    return {"file": out.name, "kind": "video" if ext in VIDEO_EXTS else "image", "source": "upload",
            "credit": Path(filename).name}


# ------------------------------------------------------------------ icone do tema (offline)

def _hex(c: str, default: tuple[int, int, int] = (34, 211, 238)) -> tuple[int, int, int]:
    try:
        c = c.lstrip("#")
        return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    except Exception:  # noqa: BLE001
        return default


ICON_BY_TYPE = {"compare": "chart", "negation": "warning"}


def icon_for(scene: dict[str, Any]) -> str | None:
    """Icone que combina com a fala, ou None (um icone qualquer so atrapalha: o cartao fica com a palavra)."""
    ws = [{"w": w} for w in (scene.get("text") or "").split()]
    topics = broll.match_topics(ws, list(range(len(ws)))) if ws else []
    for f in sorted(topics, key=lambda f: -broll.TOPICS[f["topic"]]["prio"]):
        return "money" if f["topic"] == "numero" else broll.TOPICS[f["topic"]]["icon"]
    return ICON_BY_TYPE.get(scene.get("type", ""))


def theme_card(scene: dict[str, Any], theme: dict[str, Any], w: int, h: int, out: Path) -> Path:
    """Fundo no estilo do template (grid neon / escuro) com icone grande e a palavra-chave."""
    accent = _hex(theme.get("accent", "#22D3EE"))
    bg = _hex(theme.get("bg_color", "#0B1020"), (11, 16, 32))
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    # brilho radial da cor do tema
    glow = Image.new("RGB", (w, h), (0, 0, 0))
    r0 = int(min(w, h) * 0.55)
    ImageDraw.Draw(glow).ellipse([w // 2 - r0, int(h * 0.42) - r0, w // 2 + r0, int(h * 0.42) + r0],
                                 fill=tuple(int(c * 0.45) for c in accent))
    img = Image.blend(img, glow.filter(ImageFilter.GaussianBlur(r0 // 2)), 0.6)
    d = ImageDraw.Draw(img)
    if theme.get("background") == "grid":
        gc = tuple(int(b + (g - b) * 0.22) for g, b in zip(_hex(theme.get("grid_color", "#7C3AED")), bg))
        cell = max(40, min(w, h) // 18)
        for x in range(0, w, cell):
            d.line([(x, 0), (x, h)], fill=gc, width=1)
        for y in range(0, h, cell):
            d.line([(0, y), (w, y)], fill=gc, width=1)
    r = int(min(w, h) * 0.2)
    cx, cy = w // 2, int(h * 0.42)
    icon = icon_for(scene)
    label = (scene.get("keyword") or "").upper()[:28]
    if not icon:
        if label:
            font = broll._fit(label, "Anton-Regular.ttf", int(w * 0.84), int(h * 0.16))
            d.text((cx, cy), label, font=font, fill=(255, 255, 255), anchor="mm",
                   stroke_width=max(2, font.size // 22), stroke_fill=accent)
        img.save(out, quality=92)
        return out
    ring = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([cx - r * 1.3, cy - r * 1.3, cx + r * 1.3, cy + r * 1.3], fill=accent + (150,))
    img = img.convert("RGBA")
    img.alpha_composite(ring.filter(ImageFilter.GaussianBlur(r // 3)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent + (255,))
    broll.draw_icon(d, icon, cx, cy, int(r * 0.75))
    if label:
        font = broll._fit(label, "Anton-Regular.ttf", int(w * 0.8), int(h * 0.09))
        d.text((cx, cy + int(r * 1.75)), label, font=font, fill=(255, 255, 255, 255), anchor="mm",
               stroke_width=max(2, font.size // 18), stroke_fill=(0, 0, 0, 255))
    img.convert("RGB").save(out, quality=92)
    return out


# ------------------------------------------------------------------ escolha automatica

def auto_pick(scene: dict[str, Any], provider: str, theme: dict[str, Any], dst_dir: Path, w: int, h: int,
              used: set[str], card: bool = True) -> dict[str, Any] | None:
    """Escolhe o fundo da cena. Sem achar nada, gera o cartao do tema (ou devolve None com card=False)."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    vertical = h > w
    q, qen = scene.get("query") or scene.get("keyword") or "", scene.get("query_en") or ""
    if provider == "ai" and ai_image.status()["kind"] != "local":
        out = dst_dir / f"ia_{scene['id']}_{hashlib.sha1(q.encode()).hexdigest()[:8]}.jpg"
        if out.exists() or ai_image.generate(ai_image.prompt_for(scene, theme), w, h, out):
            return {"file": out.name, "kind": "image", "source": "ai", "credit": "Imagem gerada por IA"}
    if provider not in ("icon", "ai"):
        order = [provider] if provider in ("local", "pexels", "pixabay", "openverse") else \
            ["local", "pexels", "pixabay", "openverse"]
        for name in order:
            for c in search(q, name, vertical, qen):
                key = f"{c['provider']}:{c['id']}"
                if key in used:
                    continue
                img = fetch(c, dst_dir)
                if img:
                    used.add(key)
                    img["ref"] = key
                    return img
    if not card:
        return None
    out = dst_dir / f"icone_{scene['id']}_{hashlib.sha1((q + theme.get('id', '')).encode()).hexdigest()[:8]}.jpg"
    theme_card(scene, theme, w, h, out)
    return {"file": out.name, "kind": "card", "source": "icon", "credit": "Ícone do tema"}


def ai_file(scene: dict[str, Any], prompt: str, seed: int, dst_dir: Path) -> Path:
    return dst_dir / f"ia_{scene['id']}_{hashlib.sha1(f'{prompt}|{seed}'.encode()).hexdigest()[:10]}.jpg"


def cover(src: Path, out: Path, w: int, h: int) -> Path:
    with Image.open(src) as im:
        im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h), Image.Resampling.LANCZOS)
        im.save(out, quality=93)
    return out
