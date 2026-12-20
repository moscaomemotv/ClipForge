"""Gerador de thumbnails virais (1280x720) a partir do proprio video.

1. Amostra ~28 quadros e pontua cada um: rosto grande (OpenCV), nitidez, cor e exposicao.
2. Monta 3 layouts no estilo das thumbs que mais performam:
   - "impacto": rosto grande de um lado, texto gigante do outro, seta e fundo vibrante
   - "faixa":   cena inteira saturada + faixa amarela inclinada com o texto
   - "selo":    rosto + selo com numero/valor (ex.: "R$ 10 MIL", "35%") e borda neon
3. Com o pacote opcional `rembg`, recorta a pessoa do fundo (contorno branco + brilho).

Tudo local (Pillow + OpenCV), saida JPG < 2 MB (limite do YouTube).
"""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

from ...config import FONTS_DIR
from ...core import ffmpeg

W, H = 1280, 720
YELLOW, RED, WHITE, BLACK, GREEN = (255, 230, 0), (255, 38, 38), (255, 255, 255), (0, 0, 0), (40, 230, 90)
FONTS = {"Anton": "Anton-Regular.ttf", "Montserrat Black": "Montserrat-Black.ttf",
         "Bebas Neue": "BebasNeue-Regular.ttf", "Poppins": "Poppins-Bold.ttf"}

STOP = set("""a o e as os um uma uns umas de do da dos das no na nos nas em por para pra pro com sem que
se ser e foi era sao tem ter ja nao sim mais menos muito muita isso esse essa este esta aqui ali la eu tu
ele ela nos voces voce vc eles elas meu minha seu sua como quando onde porque pq mas ou entao tipo assim
ai ne la gente coisa vai vou fazer faz feito ate tambem so bem bom boa agora hoje vamos olha cara mano""".split())


# ------------------------------------------------------------------ escolha dos quadros

def _hex(c: str | None, default: tuple[int, int, int]) -> tuple[int, int, int]:
    if c and re.fullmatch(r"#[0-9a-fA-F]{6}", c):
        return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]
    return default


def sample_frames(src: Path, duration: float, out_dir: Path, n: int = 28) -> list[tuple[float, Path]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames = []
    start, end = min(1.0, duration * 0.05), max(duration - 0.5, 0.1)
    for i in range(n):
        t = start + (end - start) * (i + 0.5) / n
        p = out_dir / f"f{i:02d}.jpg"
        try:
            ffmpeg.run([ffmpeg.FFMPEG, "-hide_banner", "-nostdin", "-y", "-ss", f"{t:.2f}", "-i", str(src),
                        "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "2", str(p)])
            if p.exists():
                frames.append((t, p))
        except ffmpeg.FFmpegError:
            continue
    return frames


def score_frame(path: Path) -> dict[str, Any]:
    import cv2

    from ..clips.reframe import detect_faces

    img = cv2.imread(str(path))
    if img is None:
        return {"score": -1}
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    b, g, r = [c.astype(float) for c in cv2.split(img)]
    rg, yb = np.abs(r - g), np.abs(0.5 * (r + g) - b)
    colorful = float(np.sqrt(rg.std() ** 2 + yb.std() ** 2) + 0.3 * np.sqrt(rg.mean() ** 2 + yb.mean() ** 2))
    bright = float(gray.mean())
    faces = detect_faces(img)
    face = max(faces, key=lambda f: f[2] * f[3]) if faces else None
    face_ratio = (face[2] * face[3]) / (w * h) if face else 0.0
    s = (min(1.0, math.log1p(sharp) / 7) * 1.0 + min(1.0, colorful / 90) * 0.8
         + (1.0 - abs(bright - 125) / 125) * 0.6 + (min(1.0, face_ratio * 25) * 2.2 if face else 0))
    return {"score": round(s, 3), "face": face, "size": (w, h), "sharp": sharp, "faces": len(faces)}


def best_frames(frames: list[tuple[float, Path]], k: int = 3, min_gap: float = 4.0) -> list[dict[str, Any]]:
    scored = [{"t": t, "path": p, **score_frame(p)} for t, p in frames]
    scored.sort(key=lambda x: x["score"], reverse=True)
    picked: list[dict[str, Any]] = []
    for s in scored:
        if all(abs(s["t"] - q["t"]) >= min_gap for q in picked):
            picked.append(s)
        if len(picked) == k:
            break
    while len(picked) < k and scored:
        picked.append(scored[len(picked) % len(scored)])
    return picked


# ------------------------------------------------------------------ textos

def keywords(words: list[dict[str, Any]], n: int = 3) -> list[str]:
    toks = [re.sub(r"[^\wÀ-ú]", "", w["w"].lower()) for w in words]
    cnt = Counter(t for t in toks if len(t) > 3 and t not in STOP and not t.isdigit())
    return [w for w, _ in cnt.most_common(n)]


def suggest_texts(title: str, words: list[dict[str, Any]]) -> list[str]:
    title = (title or "").strip()
    kws = [k.upper() for k in keywords(words, 3)] or ["ISSO"]
    nums = re.findall(r"(?:R\$\s?)?\d+[.,]?\d*\s?(?:%|mil|k|reais|dias|horas|h)?", " ".join(w["w"] for w in words), re.I)
    base = []
    if title:
        base.append(" ".join(title.upper().split()[:5]))
    base += [f"O SEGREDO DO {kws[0]}", "EU NÃO ACREDITEI", f"{kws[0]} EM 24H" if not nums else f"{nums[0].upper()} EM {kws[0]}",
             "NINGUÉM TE CONTA ISSO", f"PAREI DE {kws[-1]}"]
    out: list[str] = []
    for b in base:
        if b and b not in out:
            out.append(b)
    return out[:3]


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    path = FONTS_DIR / FONTS.get(name, "Anton-Regular.ttf")
    try:
        return ImageFont.truetype(str(path), size)
    except OSError:
        return ImageFont.load_default(size)


def _wrap(words: list[str], lines: int) -> list[list[str]]:
    """Divide as palavras em N linhas o mais equilibradas possivel."""
    if lines <= 1 or len(words) <= 1:
        return [words]
    best, best_cost = [words], 1e9
    total = sum(len(w) for w in words)
    import itertools

    for cuts in itertools.combinations(range(1, len(words)), min(lines - 1, len(words) - 1)):
        parts, prev = [], 0
        for c in (*cuts, len(words)):
            parts.append(words[prev:c])
            prev = c
        cost = max(sum(len(w) for w in p) + len(p) for p in parts) - total / len(parts)
        if cost < best_cost:
            best, best_cost = parts, cost
    return best


def fit_text(text: str, font: str, box_w: int, box_h: int, max_lines: int = 3) -> tuple[list[str], ImageFont.FreeTypeFont]:
    words = text.split()
    best: tuple[int, list[str]] = (0, [text])
    for n in range(1, min(max_lines, len(words)) + 1):
        lines = [" ".join(p) for p in _wrap(words, n)]
        lo, hi = 20, 260
        while lo < hi:
            mid = (lo + hi + 1) // 2
            f = _font(font, mid)
            wmax = max(f.getbbox(ln)[2] for ln in lines)
            htot = sum(f.getbbox(ln)[3] - f.getbbox(ln)[1] for ln in lines) + int(mid * 0.12) * (n - 1)
            if wmax <= box_w and htot <= box_h:
                lo = mid
            else:
                hi = mid - 1
        if lo > best[0]:
            best = (lo, lines)
    return best[1], _font(font, best[0])


def _highlight_word(lines: list[str]) -> str:
    words = [w for ln in lines for w in ln.split()]
    nums = [w for w in words if re.search(r"\d", w)]
    if nums:
        return nums[0]
    return max(words, key=len) if words else ""


def draw_text_block(canvas: Image.Image, lines: list[str], font: ImageFont.FreeTypeFont, x: int, y: int,
                    box_w: int, align: str = "left", color=WHITE, hl_color=YELLOW, rotate: float = -2.0) -> None:
    """Texto grosso com contorno preto, sombra e a palavra-chave destacada em outra cor."""
    size = font.size
    stroke = max(4, size // 9)
    hl = _highlight_word(lines)
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    shadow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d, ds = ImageDraw.Draw(layer), ImageDraw.Draw(shadow)
    cy = y
    gap = int(size * 0.12)
    for ln in lines:
        bb = font.getbbox(ln)
        lw, lh = bb[2] - bb[0], bb[3] - bb[1]
        cx = x if align == "left" else x + (box_w - lw) // 2 if align == "center" else x + box_w - lw
        for word in ln.split(" "):
            ww = font.getbbox(word + " ")[2]
            fill = hl_color if word == hl else color
            ds.text((cx + size // 14, cy - bb[1] + size // 12), word, font=font, fill=(0, 0, 0, 200),
                    stroke_width=stroke, stroke_fill=(0, 0, 0, 200))
            d.text((cx, cy - bb[1]), word, font=font, fill=fill, stroke_width=stroke, stroke_fill=BLACK)
            cx += ww
        cy += lh + gap
    shadow = shadow.filter(ImageFilter.GaussianBlur(size // 10))
    merged = Image.alpha_composite(shadow, layer)
    if rotate:
        merged = merged.rotate(rotate, resample=Image.BICUBIC, center=(x + box_w // 2, (y + cy) // 2))
    canvas.alpha_composite(merged)


def draw_arrow(canvas: Image.Image, tail: tuple[int, int], head: tuple[int, int], color=RED, width: int = 34) -> None:
    d = ImageDraw.Draw(canvas)
    ang = math.atan2(head[1] - tail[1], head[0] - tail[0])
    length = math.dist(tail, head)
    hl, hw = width * 2.2, width * 2.0
    pts_local = [(0, -width / 2), (length - hl, -width / 2), (length - hl, -hw), (length, 0),
                 (length - hl, hw), (length - hl, width / 2), (0, width / 2)]
    ca, sa = math.cos(ang), math.sin(ang)
    pts = [(tail[0] + px * ca - py * sa, tail[1] + px * sa + py * ca) for px, py in pts_local]
    d.polygon(pts, fill=color, outline=BLACK, width=7)


def _boost(img: Image.Image, sat: float = 1.45, contrast: float = 1.18, bright: float = 1.05) -> Image.Image:
    img = ImageEnhance.Color(img).enhance(sat)
    img = ImageEnhance.Contrast(img).enhance(contrast)
    img = ImageEnhance.Brightness(img).enhance(bright)
    return img.filter(ImageFilter.UnsharpMask(radius=2, percent=90, threshold=3))


def _cover(img: Image.Image, w: int, h: int, focus: tuple[float, float] = (0.5, 0.5), zoom: float = 1.0,
           target: tuple[float, float] = (0.5, 0.5)) -> Image.Image:
    """Recorta/escala para preencher w x h levando o ponto de foco (0..1) para a posicao `target`."""
    iw, ih = img.size
    k = max(w / iw, h / ih) * zoom
    img = img.resize((max(w, int(iw * k)), max(h, int(ih * k))), Image.LANCZOS)
    iw, ih = img.size
    x = int(min(max(focus[0] * iw - w * target[0], 0), iw - w))
    y = int(min(max(focus[1] * ih - h * target[1], 0), ih - h))
    return img.crop((x, y, x + w, y + h))


def cutout(img: Image.Image) -> Image.Image | None:
    """Pessoa recortada (RGBA) com o rembg, se estiver instalado (opcional)."""
    try:
        from rembg import remove  # type: ignore
    except Exception:  # noqa: BLE001
        return None
    try:
        out = remove(img.convert("RGB"))
        return out if isinstance(out, Image.Image) else None
    except Exception:  # noqa: BLE001
        return None


def _outline(sub: Image.Image, px: int = 12, color=WHITE, glow=YELLOW) -> Image.Image:
    a = sub.split()[-1]
    big = a.filter(ImageFilter.MaxFilter(px * 2 + 1))
    glow_a = big.filter(ImageFilter.GaussianBlur(px * 1.6))
    out = Image.new("RGBA", sub.size, (0, 0, 0, 0))
    out.alpha_composite(Image.merge("RGBA", (*[Image.new("L", sub.size, c) for c in glow], glow_a)))
    out.alpha_composite(Image.merge("RGBA", (*[Image.new("L", sub.size, c) for c in color], big)))
    out.alpha_composite(sub)
    return out


# ------------------------------------------------------------------ layouts

def _face_focus(info: dict[str, Any]) -> tuple[float, float, float]:
    """(fx, fy, altura relativa) do rosto principal; sem rosto = centro."""
    f = info.get("face")
    w, h = info.get("size") or (1280, 720)
    if not f:
        return 0.5, 0.45, 0.0
    x, y, fw, fh = f
    return (x + fw / 2) / w, (y + fh / 2) / h, fh / h


def layout_impacto(frame: Image.Image, info: dict[str, Any], text: str, accent=YELLOW, font="Anton",
                   use_cutout: bool = True) -> Image.Image:
    fx, fy, fh = _face_focus(info)
    face_right = fx >= 0.5
    zoom = min(2.2, max(1.0, 0.42 / fh)) if fh else 1.15
    tx = 0.72 if face_right else 0.28
    canvas = Image.new("RGBA", (W, H), BLACK)
    bg = _boost(_cover(frame, W, H, (fx, fy), zoom, (tx, 0.5))).convert("RGBA")
    sub = cutout(bg) if use_cutout else None
    if sub is not None:
        blur = ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(14))).enhance(0.55)
        tint = Image.new("RGBA", (W, H), (*accent, 60))
        canvas.alpha_composite(Image.alpha_composite(blur, tint))
        canvas.alpha_composite(_outline(sub, 10, WHITE, accent))
    else:
        canvas.alpha_composite(bg)
    # escurece o lado do texto
    grad = Image.linear_gradient("L").rotate(90 if face_right else -90).resize((W, H))
    grad = grad.point(lambda v: int(v * 0.85))
    canvas.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (W, H), 0)] * 3, grad)))
    box_x = 40 if face_right else int(W * 0.47)
    box_w = int(W * 0.5)
    lines, f = fit_text(text, font, box_w, int(H * (0.62 if fh else 0.76)), 3)
    draw_text_block(canvas, lines, f, box_x, int(H * 0.08), box_w, "left", WHITE, accent, -3 if face_right else 3)
    if fh:  # seta saindo de baixo do texto em direcao ao rosto
        head_x = int(W * tx) + (-int(W * 0.15) if face_right else int(W * 0.15))
        tail_x = box_x + int(box_w * (0.35 if face_right else 0.65))
        draw_arrow(canvas, (tail_x, int(H * 0.9)), (head_x, int(H * 0.74)), width=30)
    return canvas


def layout_faixa(frame: Image.Image, info: dict[str, Any], text: str, accent=YELLOW, font="Montserrat Black") -> Image.Image:
    fx, fy, fh = _face_focus(info)
    canvas = _boost(_cover(frame, W, H, (fx, min(fy, 0.45)), 1.1 if fh else 1.0), 1.55, 1.2).convert("RGBA")
    vign = Image.radial_gradient("L").resize((W, H)).point(lambda v: int(v * 0.75))
    canvas.alpha_composite(Image.merge("RGBA", (*[Image.new("L", (W, H), 0)] * 3, vign)))
    band = Image.new("RGBA", (W + 200, int(H * 0.30)), (*accent, 255))
    bd = ImageDraw.Draw(band)
    lines, f = fit_text(text, font, W - 160, int(band.height * 0.78), 2)
    ty = (band.height - sum(f.getbbox(ln)[3] - f.getbbox(ln)[1] for ln in lines) - int(f.size * 0.12) * (len(lines) - 1)) // 2
    for ln in lines:
        bb = f.getbbox(ln)
        bd.text(((band.width - (bb[2] - bb[0])) // 2, ty - bb[1]), ln, font=f, fill=BLACK)
        ty += bb[3] - bb[1] + int(f.size * 0.12)
    band = ImageOps.expand(band, border=8, fill=BLACK).rotate(-4, resample=Image.BICUBIC, expand=True)
    canvas.alpha_composite(band, (-110, H - band.height + 30))
    return canvas


def layout_selo(frame: Image.Image, info: dict[str, Any], text: str, badge: str, accent=GREEN,
                font="Anton") -> Image.Image:
    fx, fy, fh = _face_focus(info)
    zoom = min(2.0, max(1.0, 0.5 / fh)) if fh else 1.2
    canvas = _boost(_cover(frame, W, H, (fx, fy), zoom), 1.4).convert("RGBA")
    d = ImageDraw.Draw(canvas)
    d.rectangle((6, 6, W - 7, H - 7), outline=accent, width=12)
    # selo
    bf = _font(font, 120)
    bw = bf.getbbox(badge)[2] + 80
    sel = Image.new("RGBA", (bw, 190), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sel)
    sd.rounded_rectangle((0, 0, bw - 1, 189), 34, fill=(*accent, 255), outline=BLACK, width=8)
    bb = bf.getbbox(badge)
    sd.text(((bw - (bb[2] - bb[0])) // 2 - bb[0], (190 - (bb[3] - bb[1])) // 2 - bb[1]), badge, font=bf,
            fill=WHITE, stroke_width=6, stroke_fill=BLACK)
    sel = sel.rotate(6, resample=Image.BICUBIC, expand=True)
    left = fx >= 0.5
    canvas.alpha_composite(sel, (40 if left else W - sel.width - 40, 40))
    lines, f = fit_text(text, font, int(W * 0.55), int(H * 0.4), 2)
    draw_text_block(canvas, lines, f, 40 if left else int(W * 0.42), int(H * 0.52), int(W * 0.55),
                    "left", WHITE, YELLOW, -2)
    return canvas


def _badge_from(text: str) -> str:
    m = re.search(r"(R\$\s?\d+[\d.,]*\s?(?:MIL|K|MI)?|\d+[\d.,]*\s?(?:%|MIL|K|H|DIAS))", text.upper())
    return m.group(1) if m else "NOVO!"


def save_jpg(img: Image.Image, out: Path) -> Path:
    rgb = img.convert("RGB")
    for q in (92, 86, 80, 72):
        rgb.save(out, "JPEG", quality=q, optimize=True, progressive=True)
        if out.stat().st_size < 1_900_000:
            break
    return out


def generate(src: Path, duration: float, out_dir: Path, texts: list[str], accent: str | None = None,
             font: str = "Anton", on_progress=None, at: float | None = None) -> list[dict[str, Any]]:
    prog = on_progress or (lambda *_: None)
    prog(0.05, "Escolhendo os melhores quadros...")
    if at is not None:
        p = out_dir / "_quadros"
        p.mkdir(parents=True, exist_ok=True)
        q = p / "escolhido.jpg"
        ffmpeg.run([ffmpeg.FFMPEG, "-hide_banner", "-nostdin", "-y", "-ss", f"{at:.2f}", "-i", str(src),
                    "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "2", str(q)])
        frames = [(at, q)]
    else:
        frames = sample_frames(src, duration, out_dir / "_quadros")
    if not frames:
        raise RuntimeError("Nao consegui extrair quadros do video")
    picks = best_frames(frames, 3)
    prog(0.5, "Montando as thumbnails...")
    acc = _hex(accent, YELLOW)
    texts = (texts + ["ASSISTA ATÉ O FIM"] * 3)[:3]
    makers = [
        ("impacto", lambda fr, inf, tx: layout_impacto(fr, inf, tx, acc, font)),
        ("faixa", lambda fr, inf, tx: layout_faixa(fr, inf, tx, acc, "Montserrat Black")),
        ("selo", lambda fr, inf, tx: layout_selo(fr, inf, tx, _badge_from(tx), GREEN if acc == YELLOW else acc, font)),
    ]
    out = []
    for i, (name, fn) in enumerate(makers):
        pk = picks[i % len(picks)]
        frame = Image.open(pk["path"]).convert("RGB")
        img = fn(frame, pk, texts[i].upper())
        path = save_jpg(img, out_dir / f"thumb_{name}.jpg")
        out.append({"layout": name, "path": path, "text": texts[i].upper(), "t": round(pk["t"], 2),
                    "score": pk["score"], "face": bool(pk.get("face"))})
        prog(0.5 + 0.45 * (i + 1) / 3, "Montando as thumbnails...")
    return out
