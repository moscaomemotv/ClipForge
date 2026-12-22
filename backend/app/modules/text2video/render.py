"""Montagem do Texto para Video (FFmpeg, mantem o encoder AMD):

1. narracao: falas das cenas em sequencia (ou o audio enviado), volume padronizado;
2. cada cena vira um clipe: imagem com Ken Burns (zoom/pan suave, nunca parada) ou video curto em loop;
3. transicoes suaves entre as cenas (xfade) + legenda dinamica e elementos do template por cima (ASS):
   gancho em pilula, lista numerada item por item, comparacao, texto riscado na negacao, palavra/numero grande;
4. efeitos sonoros por cena + trilha de fundo com auto-ducking (abaixa sozinha quando a voz fala);
5. capa/thumbnail + texto do post, prontos para a Revisao Rapida e para as Redes Sociais.
"""
from __future__ import annotations

import json
import os
import shutil
import textwrap
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw, ImageOps

from ...core import ffmpeg, sfx, subtitles
from ...core.subtitles import _esc, _tag_color, _ts_ass, ass_color
from ..youtube import pipeline as ytp
from ..youtube import thumbnail
from . import images, narration

Progress = Callable[[float, str | None], None]
FPS = 30
LEAD = 0.25            # respiro antes da primeira fala
GAP = 0.16             # pausa entre as falas das cenas
TAIL = 0.9             # respiro no final
FORMATS = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
KB_AMOUNT = {"sutil": 0.10, "equilibrada": 0.15, "dinamica": 0.22}
TRANS_T = {"sutil": 0.5, "equilibrada": 0.4, "dinamica": 0.3}
TRANS_CYCLE = {"sutil": ["fade"], "equilibrada": ["fade", "smoothleft", "fade", "smoothup"],
               "dinamica": ["smoothleft", "circleopen", "slideup", "smoothright", "fadeblack"]}
TRANSITIONS = ("auto", "fade", "dissolve", "smoothleft", "smoothright", "smoothup", "slideleft", "slideup",
               "circleopen", "fadeblack", "wipeleft", "none")
KENBURNS = ("in", "out", "left", "right", "up", "down")


def _noop(_v: float, _m: str | None = None) -> None:
    pass


# ------------------------------------------------------------------ tempos

def resolve_times(sc: dict[str, Any], ws: list[dict[str, Any]]) -> dict[str, Any]:
    """Indices de palavra ("t_i", "t_right_i", "count_at_i", tambem nos sons) -> segundos absolutos nesta montagem."""
    sc = json.loads(json.dumps(sc))

    def at(i: Any) -> float:
        return float(ws[max(0, min(int(i), len(ws) - 1))]["s"]) if ws else float(sc["start"])

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for key in ("t", "t_right", "count_at"):
                if f"{key}_i" in o:
                    o[key] = at(o[f"{key}_i"])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(sc.get("data") or {})
    walk(sc.get("sfx") or [])
    return sc


def layout(project: dict[str, Any], pdir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], float]:
    """Cenas ativas com inicio/fim absolutos + todas as palavras com tempo absoluto + duracao total."""
    scenes = [s for s in project["scenes"] if s.get("enabled", True)]
    if not scenes:
        raise ValueError("Nenhuma cena ativa para renderizar.")
    words: list[dict[str, Any]] = []
    out: list[dict[str, Any]] = []
    if project.get("mode") == "upload":
        for sc in scenes:
            s, e = float(sc["start"]), float(sc["end"])
            ws = [{**w, "s": round(w["s"] + s, 3), "e": round(w["e"] + s, 3)} for w in sc.get("words") or []]
            if " ".join(w["w"] for w in ws) != " ".join((sc.get("text") or "").split()):
                ws = [{**w, "s": w["s"] + s, "e": w["e"] + s}
                      for w in narration.scale_words((sc.get("text") or "").split(), max(0.3, e - s))]
            out.append(resolve_times({**sc, "start": s, "end": e}, ws))
            words += ws
        total = max(float(project.get("audio", {}).get("seconds") or 0), out[-1]["end"]) + 0.3
        out[0]["start"] = 0.0
        out[-1]["end"] = total
        return out, words, total
    t = LEAD
    for i, sc in enumerate(scenes):
        a = sc.get("audio") or {}
        secs = float(a.get("seconds") or 0)
        start = 0.0 if i == 0 else t
        ws = [{"w": w["w"], "s": round(w["s"] + t, 3), "e": round(w["e"] + t, 3)} for w in a.get("words") or []]
        words += ws
        t += secs + GAP
        out.append(resolve_times({**sc, "start": round(start, 3), "end": round(t, 3),
                                  "speech_at": round(t - secs - GAP, 3)}, ws))
    total = round(t - GAP + TAIL, 3)
    out[-1]["end"] = total
    return out, words, total


def build_narration(project: dict[str, Any], pdir: Path, scenes: list[dict[str, Any]], total: float,
                    out: Path) -> Path:
    raw = out.with_suffix(".raw.wav")
    if project.get("mode") == "upload":
        src = pdir / project["audio"]["file"]
        ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", src, "-ac", "1", "-ar", "48000",
                                     "-af", f"apad=whole_dur={total:.3f}", "-t", f"{total:.3f}", "-c:a", "pcm_s16le", raw))
    else:
        parts: list[tuple[Path | None, float]] = [(None, LEAD)]
        for sc in scenes:
            parts += [(pdir / "audio" / sc["audio"]["file"], 0.0), (None, GAP)]
        parts.append((None, TAIL))
        narration.join_wavs(parts, raw)
    ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", raw, "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
                                 "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", out))
    raw.unlink(missing_ok=True)
    return out


# ------------------------------------------------------------------ clipes das cenas

def kenburns_filter(effect: str, n: int, w: int, h: int, amount: float) -> str:
    a = max(0.04, min(0.4, amount))
    cx, cy = "(iw-iw/zoom)/2", "(ih-ih/zoom)/2"
    p = f"on/{max(1, n - 1)}"
    z, x, y = f"{1 + a:.3f}", cx, cy
    if effect == "in":
        z = f"1+{a:.3f}*{p}"
    elif effect == "out":
        z = f"{1 + a:.3f}-{a:.3f}*{p}"
    elif effect == "left":
        x = f"(iw-iw/zoom)*(1-{p})"
    elif effect == "right":
        x = f"(iw-iw/zoom)*{p}"
    elif effect == "up":
        y = f"(ih-ih/zoom)*(1-{p})"
    elif effect == "down":
        y = f"(ih-ih/zoom)*{p}"
    return f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={w}x{h}:fps={FPS},setsar=1,format=yuv420p"


def scene_clip(src: Path, kind: str, dur: float, effect: str, w: int, h: int, amount: float, out: Path) -> Path:
    n = max(2, int(round(dur * FPS)))
    if kind == "video":
        vf = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={FPS},setsar=1,format=yuv420p"
        cmd = ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-stream_loop", "-1", "-i", src, "-t", f"{n / FPS:.3f}",
                                "-vf", vf, "-an", "-frames:v", str(n), *ffmpeg.intermediate_args(), out)
    else:
        # imagem 2x maior que a tela: o zoom/pan fica suave (sem "tremer")
        big = out.with_suffix(".src.jpg")
        images.cover(src, big, w * 2, h * 2)
        cmd = ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", big,
                                "-vf", kenburns_filter(effect if effect in KENBURNS else "in", n, w, h, amount),
                                "-frames:v", str(n), "-an", *ffmpeg.intermediate_args(), out)
    ffmpeg.run(cmd)
    return out


def transition_for(sc: dict[str, Any], i: int, intensity: str, theme: dict[str, Any]) -> tuple[str, float]:
    tr = sc.get("transition") or "auto"
    t = TRANS_T.get(intensity, 0.4)
    if tr == "none":
        return "fade", 0.04
    if tr in TRANSITIONS and tr != "auto":
        return tr, t
    cyc = TRANS_CYCLE.get(intensity, TRANS_CYCLE["equilibrada"])
    if theme.get("transition") == "glow" and intensity != "sutil":
        cyc = ["fadewhite"] + cyc
    return cyc[i % len(cyc)], t


# ------------------------------------------------------------------ elementos do template (ASS)

def overlay_styles(theme: dict[str, Any], w: int, h: int) -> list[str]:
    s = min(w, h) / 1080
    font = theme.get("font") or "Montserrat Black"
    acc = theme.get("accent") or "#22D3EE"
    dark = "#0B1020"

    def st(name: str, size: int, prim: str, outline_c: str, back: str, border: int, outline: float, shadow: float,
           align: int, bold: int = -1) -> str:
        return (f"Style: {name},{font},{int(size * s)},{ass_color(prim)},{ass_color(prim)},{outline_c},{back},{bold},0,0,0,"
                f"100,100,0,0,{border},{outline * s:.1f},{shadow * s:.1f},{align},40,40,40,1")

    return [
        st("T2VPill", 62, dark, ass_color(acc), ass_color(acc), 3, 18, 0, 8),
        st("T2VBig", 150, "#FFFFFF", ass_color(acc), ass_color("#000000", 0.5), 1, 6, 3, 5),
        st("T2VItem", 64, "#FFFFFF", ass_color(dark, 0.25), ass_color(dark, 0.25), 3, 14, 0, 7),
        st("T2VCmp", 58, "#FFFFFF", ass_color(acc), ass_color(acc), 3, 16, 0, 5),
        st("T2VStrike", 84, "#FFFFFF", ass_color("#000000"), ass_color("#000000", 0.4), 1, 6, 2, 8),
    ]


def _ev(layer: int, s: float, e: float, style: str, text: str) -> str:
    return f"Dialogue: {layer},{_ts_ass(s)},{_ts_ass(e)},{style},,0,0,0,,{text}"


def _side(v: Any, default: str) -> str:
    """Lado da comparacao: texto simples ou {label, stat, sub} do Diretor de Edicao."""
    if isinstance(v, dict):
        v = " ".join(str(v.get(k) or "") for k in ("label", "stat", "sub")).strip()
    return _esc(str(v or default)).upper()[:26]


def overlay_events(scenes: list[dict[str, Any]], theme: dict[str, Any], w: int, h: int) -> list[str]:
    acc = _tag_color(theme.get("accent") or "#22D3EE")
    red = _tag_color("#F43F5E")
    white = _tag_color("#FFFFFF")
    pop = r"\fscx70\fscy70\t(0,140,\fscx106\fscy106)\t(140,220,\fscx100\fscy100)"
    evs: list[str] = []
    # listas: cenas "list" seguidas (ate 1 cena no meio) formam um grupo e os itens vao se acumulando
    groups: list[list[dict[str, Any]]] = []
    last_i = -9
    for i, sc in enumerate(scenes):
        if sc.get("type") == "list":
            if groups and i - last_i <= 2:
                groups[-1].append(sc)
            else:
                groups.append([sc])
            last_i = i
    for g in groups:
        g_end = g[-1]["end"]
        top = h * (0.16 if h > w else 0.14)
        lh = min(w, h) * 0.095
        items: list[tuple[float, float, str]] = []      # (aparece, fim da cena, texto)
        for sc in g:
            d = sc.get("data") or {}
            its = d["items"] if isinstance(d.get("items"), list) else [{"text": sc.get("keyword") or ""}]
            for it in its:
                txt = str((it.get("text") if isinstance(it, dict) else it) or "").strip()
                t0 = float(it.get("t") or sc["start"]) if isinstance(it, dict) else sc["start"]
                items.append((max(sc["start"], min(t0, sc["end"] - 0.2)), sc["end"], txt))
        items = items[:6]
        for k, (s0, _, txt) in enumerate(items):
            label = _esc(txt).upper()[:34]
            nxt = items[k + 1][0] if k + 1 < len(items) else g_end
            x, y = int(w * 0.07), int(top + k * lh * 1.25)
            # item atual em destaque; os anteriores ficam "marcados" (mais apagados)
            evs.append(_ev(6, s0, nxt, "T2VItem",
                           f"{{\\an7\\pos({x},{y}){pop}\\fad(120,0)}}{{\\c{acc}}}{k + 1}.{{\\c{white}}} {label}"))
            if nxt < g_end:
                evs.append(_ev(6, nxt, g_end, "T2VItem",
                               f"{{\\an7\\pos({x},{y})\\alpha&H40&}}{{\\c{acc}}}{k + 1}.{{\\c{white}}} {label}"))
    for sc in scenes:
        s, e, d = sc["start"], sc["end"], sc.get("data") or {}
        kind = sc.get("type")
        if kind == "hook":
            # ate 3 linhas, quebrando entre palavras (texto comprido nao sai mais da tela)
            title = r"\N".join(textwrap.wrap(_esc(str(d.get("title") or sc.get("keyword") or "")).upper(),
                                             22 if h > w else 40, max_lines=3, placeholder="…"))
            if title:
                evs.append(_ev(5, s, min(e, s + 3.8), "T2VPill",
                               f"{{\\an8\\pos({w // 2},{int(h * 0.085)})\\fad(150,220){pop}}}{title}"))
        elif kind == "keyword":
            val = _esc(str(d.get("value") or sc.get("keyword") or "")).upper()[:18]
            if val:
                t0 = s + 0.15
                evs.append(_ev(5, t0, min(e, t0 + 2.4), "T2VBig",
                               f"{{\\an5\\pos({w // 2},{int(h * (0.3 if h > w else 0.32))})\\blur2\\fad(80,220)"
                               f"\\fscx55\\fscy55\\t(0,160,\\fscx112\\fscy112)\\t(160,260,\\fscx100\\fscy100)}}{val}"))
        elif kind == "compare":
            left, right = _side(d.get("left"), "Antes"), _side(d.get("right"), "Depois")
            t_right = d.get("t_right") or (d.get("right").get("t") if isinstance(d.get("right"), dict) else None)
            tr = max(s + 0.5, min(float(t_right or s + 1.2), e - 0.4))
            y = int(h * (0.16 if h > w else 0.18))
            lx, rx = (w // 2, w // 2) if h > w else (int(w * 0.28), int(w * 0.72))
            ly, ry = (y, y + int(h * 0.11)) if h > w else (y, y)
            evs.append(_ev(5, s, e, "T2VCmp", f"{{\\an5\\pos({lx},{ly})\\3c{red}\\4c{red}{pop}}}{left}"))
            vs_pos = (w // 2, (ly + ry) // 2) if h > w else (w // 2, y)
            evs.append(_ev(6, s + 0.25, e, "T2VStrike", f"{{\\an5\\pos({vs_pos[0]},{vs_pos[1]})\\fscx80\\fscy80\\c{acc}}}VS"))
            evs.append(_ev(5, tr, e, "T2VCmp", f"{{\\an5\\pos({rx},{ry}){pop}}}{right}"))
        elif kind == "negation":
            txt = _esc(str(d.get("strike") or sc.get("keyword") or "")).upper()[:30]
            if txt:
                t0 = max(s, min(float(d.get("t") or s), e - 0.6))
                pos = f"\\an8\\pos({w // 2},{int(h * 0.12)})"
                evs.append(_ev(5, s, t0 + 0.45, "T2VStrike", f"{{{pos}\\fad(120,0)}}{txt}"))
                evs.append(_ev(5, t0 + 0.45, e, "T2VStrike", f"{{{pos}\\s1\\c{red}\\t(0,120,\\fscx104\\fscy104)}}{txt}"))
    return evs


def captions_ass(words: list[dict[str, Any]], scenes: list[dict[str, Any]], theme: dict[str, Any], w: int, h: int,
                 caption: dict[str, Any] | None) -> str:
    # o layout do template (camera num card) nao existe aqui: legenda sempre embaixo, na zona segura
    safe = {"position": "bottom", "margin_v": 17 if h > w else 8}
    style = subtitles.resolve_style({**(theme.get("caption") or {}), **safe, **(caption or {})})
    blocks = subtitles.build_blocks(words, int(style.get("words_per_block") or 3), int(style.get("max_chars") or 22))
    return subtitles.to_ass(blocks, w, h, style, extra_events=overlay_events(scenes, theme, w, h),
                            extra_styles=overlay_styles(theme, w, h))


# ------------------------------------------------------------------ efeitos sonoros

def plan_sfx(scenes: list[dict[str, Any]], intensity: str, enabled: bool = True, volume: float = 0.5) -> list[dict[str, Any]]:
    if not enabled:
        return []
    have = set(sfx.list_sfx())
    k = volume / 0.5
    ev: list[dict[str, Any]] = []

    def add(t: float, sound: str, vol: float) -> None:
        if sound in have:
            ev.append({"t": round(max(0.0, t), 3), "sound": sound, "vol": round(vol * k, 3)})

    for i, sc in enumerate(scenes):
        own = sc.get("sfx") or []
        if own:  # sons escolhidos pelo Diretor de Edicao
            for e in own:
                add(float(e.get("t", sc["start"])), str(e.get("sound")), float(e.get("vol", 0.5)))
            continue
        d, kind, s = sc.get("data") or {}, sc.get("type"), sc["start"]
        if kind == "hook":
            add(0.0, "whoosh", 0.5)
        elif kind == "list":
            add(s + 0.05, "pop", 0.6)
        elif kind == "negation":
            add(float(d.get("t") or s) + 0.4, "pen" if "pen" in have else "swipe", 0.55)
        elif kind == "compare":
            tr = d.get("t_right") or (d.get("right").get("t") if isinstance(d.get("right"), dict) else None)
            add(float(tr or s + 1) - 0.1, "whoosh", 0.4)
        elif kind == "keyword":
            add(s + 0.12, "ding" if intensity != "sutil" else "pop", 0.45)
        elif i and intensity != "sutil":
            add(s - (0.3 if intensity == "dinamica" else 0.1), "whoosh" if intensity == "dinamica" else "swipe",
                0.35 if intensity == "dinamica" else 0.25)
    ev.sort(key=lambda e: e["t"])
    return ev[:60]


# ------------------------------------------------------------------ capa vertical

def vertical_cover(src: Path, text: str, theme: dict[str, Any], out: Path, w: int = 1080, h: int = 1920) -> Path:
    with Image.open(src) as im:
        img = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h), Image.Resampling.LANCZOS)
    img = img.convert("RGBA")
    shade = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle([0, 0, w, int(h * 0.45)], fill=(0, 0, 0, 120))
    img.alpha_composite(shade)
    lines, font = thumbnail.fit_text(text.upper(), "Anton", int(w * 0.86), int(h * 0.26), 3)
    acc = images._hex(theme.get("accent", "#FFE600"))
    thumbnail.draw_text_block(img, lines, font, int(w * 0.07), int(h * 0.1), int(w * 0.86), "center",
                              hl_color=acc + (255,), rotate=0)
    img.convert("RGB").save(out, quality=92)
    return out


# ------------------------------------------------------------------ render completo

def render(project: dict[str, Any], pdir: Path, out_dir: Path, progress: Progress = _noop) -> dict[str, Any]:
    w, h = FORMATS.get(project.get("format", "9:16"), FORMATS["9:16"])
    intensity = project.get("intensity", "equilibrada")
    theme = project.get("theme") or {}
    work = out_dir / "_cenas"
    work.mkdir(parents=True, exist_ok=True)
    scenes, words, total = layout(project, pdir)

    progress(0.02, "Montando a narração...")
    nar = build_narration(project, pdir, scenes, total, work / "narracao.wav")

    # clipes (cada um com a sobra da transicao seguinte)
    trans = [transition_for(sc, i, intensity, theme) for i, sc in enumerate(scenes)]
    amount = KB_AMOUNT.get(intensity, 0.15)
    clips: list[Path] = []
    for i, sc in enumerate(scenes):
        progress(0.05 + 0.55 * i / len(scenes), f"Animando a cena {i + 1}/{len(scenes)} (Ken Burns)...")
        length = sc["end"] - sc["start"] + (trans[i + 1][1] if i + 1 < len(scenes) else 0.0)
        img = sc.get("image") or {}
        src = pdir / "images" / img.get("file", "") if img.get("file") else None
        if not src or not src.is_file() or img.get("kind") == "card":
            # cartao do tema e sempre redesenhado no formato/tema atual (troca de 9:16 para 16:9, de template...)
            src = work / f"cartao_{i:03d}.jpg"
            images.theme_card(sc, theme, w, h, src)
            img = {"kind": "card"}
        zoom_k = amount * (1.5 if sc.get("zoom") == "punch" else 0.7 if sc.get("zoom") == "none" else 1.0)
        clips.append(scene_clip(src, img.get("kind", "image"), length, sc.get("kenburns") or "in", w, h, zoom_k,
                                work / f"cena_{i:03d}.mp4"))

    # legendas + elementos do template
    ass = work / "legendas.ass"
    ass.write_text(captions_ass(words, scenes, theme, w, h, project.get("caption")), encoding="utf-8")

    progress(0.62, "Juntando as cenas com transições e legendas...")
    inputs: list[str] = []
    for c in clips:
        inputs += ["-i", c.name]
    inputs += ["-i", nar.name]
    parts, cur, acc_t = [], "[0:v]", 0.0
    for i in range(1, len(clips)):
        acc_t += scenes[i - 1]["end"] - scenes[i - 1]["start"]
        name, t = trans[i]
        parts.append(f"{cur}[{i}:v]xfade=transition={name}:duration={t:.3f}:offset={acc_t:.3f}[x{i}]")
        cur = f"[x{i}]"
    parts.append(f"{cur}{ffmpeg.ass_filter(ass, work)},format=yuv420p[v]")
    script = work / "montagem.filter"
    script.write_text(";\n".join(parts), encoding="utf-8")
    base = work / "base.mp4"
    cmd = ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", *inputs, *ffmpeg.filter_script_args(script.name),
                            "-map", "[v]", "-map", f"{len(clips)}:a", *ffmpeg.encode_args(), "-t", f"{total:.3f}",
                            base.name)
    ffmpeg.run_with_progress(cmd, total, lambda v, m=None: progress(0.62 + 0.25 * v, m), cwd=work)

    # efeitos + trilha com auto-ducking
    name = ffmpeg.safe_name(project.get("title") or "texto-para-video")[:40] or "texto-para-video"
    final = out_dir / f"{name}.mp4"
    events = plan_sfx(scenes, intensity, project.get("sfx", {}).get("enabled", True),
                      float(project.get("sfx", {}).get("volume", 0.5)))
    mcfg = {"volume": 0.2, "duck": 0.5, **(project.get("music") or {})}
    music = None
    notes: list[str] = []
    if mcfg.get("enabled", True) and float(mcfg.get("volume") or 0) > 0:
        music = ytp.pick_music(mcfg.get("mood", ""), mcfg.get("file"), hash(project["id"]) & 0xFFFF)
        if not music and mcfg.get("file"):
            notes.append("Trilha não encontrada em assets/music.")
    if events or music:
        ytp.mix_audio(base, final, events, music, mcfg, None, 0.0, total,
                      lambda v, m=None: progress(0.87 + 0.06 * v, "Mixando efeitos sonoros e trilha..."))
    else:
        shutil.copy2(base, final)

    # capa / thumbnails + texto do post
    progress(0.94, "Criando a capa...")
    title = (project.get("title") or "").strip()
    hook = next((s.get("data", {}).get("title") for s in scenes if s.get("type") == "hook"), "") or title
    thumbs: list[dict[str, Any]] = []
    try:
        gen = thumbnail.generate(final, total, out_dir, [t for t in [title, hook] if t] or
                                 thumbnail.suggest_texts(title, words), theme.get("accent"), "Anton")
        thumbs = [{**g, "path": g["path"]} for g in gen]
    except Exception as e:  # noqa: BLE001 - capa nao derruba o video
        notes.append(f"Thumbnail falhou: {e}")
    if h > w:
        first = scenes[0].get("image") or {}
        src = pdir / "images" / first.get("file", "") if first.get("file") else None
        if src and src.is_file() and first.get("kind") != "video":
            try:
                cov = vertical_cover(src, hook or title or scenes[0].get("keyword", ""), theme, out_dir / "capa_vertical.jpg")
                thumbs.insert(0, {"layout": "vertical", "path": cov, "text": hook or title})
            except Exception as e:  # noqa: BLE001
                notes.append(f"Capa vertical falhou: {e}")
    post = ytp.post_text(title, words, total, "texto-para-video")
    timeline = {"version": 1, "source": "script", "duration": total, "fps": FPS, "format": {"w": w, "h": h},
                "intensity": intensity, "title": title, "theme": theme,
                "scenes": [{k: v for k, v in sc.items() if k not in ("audio", "words")} for sc in scenes]}
    (out_dir / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=2), encoding="utf-8")
    if not os.getenv("CLIPFORGE_KEEP_TMP"):
        shutil.rmtree(work, ignore_errors=True)
    progress(1.0, "Pronto")
    return {"video": final, "duration": total, "thumbnails": thumbs, "post": post, "sfx": len(events),
            "music": music.name if music else None, "notes": notes, "timeline": out_dir / "timeline.json",
            "format": project.get("format", "9:16")}
