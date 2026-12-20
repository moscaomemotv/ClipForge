"""Modulo 1: Cortes Automaticos (Viral Clips)."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from ...core import (brands, burned_subs, ffmpeg, media, motion_engine, scene_planner, sfx, storyboard, subtitles,
                     templates, theme)
from ...core.download import download
from ...core.transcribe import words_in_range
from ...worker import JobContext, register
from ..captions import ensure_transcript
from . import effects, highlights, reframe

OUT_W, OUT_H = 1080, 1920


def _even(v: float) -> int:
    return max(2, int(v) // 2 * 2)


def render_clip(src: Path, info: dict[str, Any], transcript: dict[str, Any], start: float, end: float,
                out: Path, style: dict[str, Any] | None, mode: str = "auto", captions: bool = True,
                on_progress=None, motion: dict[str, Any] | None = None, title: str = "",
                graphics: dict[str, Any] | None = None, brand: dict[str, Any] | None = None,
                clean_box: dict[str, Any] | None = None, story_sfx: bool = True) -> dict[str, Any]:
    """Corta, enquadra, aplica motions/camadas do template, legenda, marca d'agua e normaliza o audio.

    graphics = {"layers": [...], "slot": {x,y,w,h,radius} | None, "content": {...}}
    Com slot, o video entra so naquele retangulo e a camada do Remotion (com o "buraco") vai por cima.
    Com camadas, o conteudo do template (prints, numeros, lista, titulo...) e montado pelo roteiro da fala
    (core/storyboard.py); o que o usuario preencheu na aba Conteudo tem prioridade.
    clean_box: regiao de legenda queimada no video original, apagada antes do enquadramento.
    graphics["director"] = {"enabled", "intensity", "theme", "scenes"}: Diretor de Edicao automatico
    (core/scene_planner.py). Ligado, o template vira so o tema visual e as cenas (gancho, lista, comparacao,
    risco, termo-chave) vem da fala; as camadas fixas do template saem e o video ocupa a tela toda.
    """
    work = out.parent
    dur = max(0.5, end - start)
    sw, sh = info["width"], info["height"]
    prog = on_progress or (lambda *_: None)
    warnings: list[str] = []
    director = (graphics or {}).get("director") or {}
    use_dir = bool(director.get("enabled"))
    layers = [] if use_dir else (graphics or {}).get("layers") or []
    slot = (graphics or {}).get("slot") if layers else None
    if slot:
        vw, vh = _even(slot["w"]), _even(slot["h"])
        sx, sy = _even(slot["x"]), _even(slot["y"])
    else:
        vw, vh, sx, sy = OUT_W, OUT_H, 0, 0
    aspect = vw / vh
    vertical = sw / sh <= aspect + 0.02
    used_mode = mode
    if vertical:
        used_mode = "fit" if not slot else "center"
    elif mode == "split" and slot:
        used_mode = "center"
    chains: list[str] = []
    coverage = None
    camera: dict[str, Any] | None = None
    heavy = bool(layers) or use_dir     # tem camada do Remotion para renderizar
    track_share = 0.3 if heavy else 0.4

    if used_mode == "split":
        # podcast: lado esquerdo em cima, lado direito embaixo (2 paineis 1080x960)
        cw = int(min(sw / 2, sh * 9 / 8)) // 2 * 2
        ch = int(cw * 8 / 9) // 2 * 2
        y = int((sh - ch) * 0.35) // 2 * 2
        xl = int((sw / 2 - cw) / 2) // 2 * 2
        xr = int(sw / 2 + (sw / 2 - cw) / 2) // 2 * 2
        half = OUT_H // 2
        chains.append(f"[0:v]split[sl][sr];[sl]crop={cw}:{ch}:{xl}:{y},scale={OUT_W}:{half}:flags=lanczos[st];"
                      f"[sr]crop={cw}:{ch}:{xr}:{y},scale={OUT_W}:{half}:flags=lanczos[sb];"
                      f"[st][sb]vstack,drawbox=x=0:y={half - 3}:w=iw:h=6:color=black@0.9:t=fill,setsar=1[vbase]")
    elif used_mode in ("auto", "center"):
        if sw / sh >= aspect:
            crop_w, crop_h, cy = _even(sh * aspect), sh, 0
        else:   # slot mais "largo" que a fonte: corta altura, puxando para cima (rostos)
            crop_w, crop_h = sw, _even(sw / aspect)
            cy = _even((sh - crop_h) * 0.3)
        cmd_file = work / f"{out.stem}.cmd"
        import numpy as np
        times, centers = np.array([0.0]), np.array([0.5])
        if used_mode == "auto" and crop_w < sw:
            an = reframe.analyze(src, start, end, on_progress=lambda p: prog(track_share * p))
            times, centers, coverage = reframe.plan_camera(an, crop_w / sw)
            camera = {**reframe.camera_stats(times, centers, an.cuts), "scene_cuts": len(an.cuts) - 1}
            if coverage < 0.15:      # quase nenhum rosto: centraliza
                used_mode = "center"
                times, centers = times[:1], centers[:1] * 0 + 0.5
        cmd_file.write_text(reframe.sendcmd_script(times, centers, sw, crop_w), encoding="utf-8")
        x0 = reframe.initial_x(centers, sw, crop_w)
        chains.append(f"[0:v]sendcmd=f='{ffmpeg.filter_path(cmd_file, work)}',"
                      f"crop={crop_w}:{crop_h}:{x0}:{cy},scale={vw}:{vh}:flags=lanczos,setsar=1[vbase]")
    else:
        # "fit": video inteiro no meio, fundo desfocado (ou 9:16 nativo redimensionado)
        chains.append(
            f"[0:v]split[a][b];[a]scale={vw}:{vh}:force_original_aspect_ratio=increase,"
            f"crop={vw}:{vh},boxblur=30:3,eq=brightness=-0.08[bg];"
            f"[b]scale={vw}:{vh}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[vbase]")

    if clean_box:   # legenda queimada no original: apaga antes de enquadrar (a nossa entra depois)
        chains = [c.replace("[0:v]", "[vsrc]", 1) for c in chains]
        chains.insert(0, f"[0:v]{burned_subs.clean_filter(clean_box)}[vsrc]")
    last = "vbase"
    words = words_in_range(transcript, start, end)
    story: dict[str, Any] | None = None
    story_events: list[dict[str, Any]] = []
    content = (graphics or {}).get("content") or {}
    if layers and (graphics or {}).get("auto_content", True):
        sb = storyboard.build(words, dur, layers, content, work, out.stem, bool((graphics or {}).get("online")))
        content, story = sb["content"], sb["story"]
        story_events = sb["sfx"] if story_sfx else []
    timeline: dict[str, Any] | None = None
    if use_dir:
        en = (graphics or {}).get("energy")
        energy = (en[0], en[1], start) if en else None
        timeline = scene_planner.plan(words, dur, director.get("intensity") or "equilibrada",
                                      theme=director.get("theme"), title=title, energy=energy)
        if director.get("scenes"):
            timeline = scene_planner.apply_edits(timeline, director["scenes"], words)
        (work / f"{out.stem}.timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
        story_events = scene_planner.sfx_events(timeline) if story_sfx else []
    mo = templates.normalize_motion(motion) if motion else None
    if mo and timeline is not None and any(s["type"] == "hook" for s in scene_planner.active(timeline)):
        mo["hook"]["enabled"] = False        # o gancho do Diretor (pilula + titulo do tema) substitui a tarja
    fps = min(float(info.get("fps") or 30) or 30, 60)
    if timeline is not None:
        zev = scene_planner.zoom_events(timeline)
    else:
        zev = effects.zoom_events(words, dur, mo["zoom"]) if mo else []
    if zev:   # zoom so no video (dentro do slot, quando houver)
        chains.append(f"[{last}]{effects.zoom_filter(zev, vw, vh, fps)}[vz]")
        last = "vz"

    inputs: list[Any] = ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src]
    if slot:
        chains.append(f"[{last}]pad={OUT_W}:{OUT_H}:{sx}:{sy}:black[vslot]")
        last = "vslot"
    if heavy and (layers or scene_planner.active(timeline or {})):
        try:
            pattern, ofps = motion_engine.render_overlay(
                {"layers": layers, "slot": slot, "words": words, "duration": dur, "title": title,
                 "content": content, "timeline": scene_planner.for_render(timeline) if timeline else None},
                work / f"{out.stem}_motion", lambda p: prog(track_share + 0.25 * p))
            inputs += ["-framerate", f"{ofps:g}", "-i", pattern.relative_to(work).as_posix()]
            chains.append(f"[{last}][1:v]overlay=0:0:eof_action=pass:format=auto[vov]")
            last = "vov"
        except motion_engine.MotionUnavailable as e:
            warnings.append(str(e))
    if mo:
        fl = effects.flash_filter(zev, dur, mo["transition"], mo["zoom"]["interval"])
        if fl:
            chains.append(f"[{last}]{fl}[vfx]")
            last = "vfx"
        pb = effects.progress_chain(last, "vpb", dur, mo["progress_bar"], OUT_W, OUT_H, fps)
        if pb:
            chains.extend(pb)
            last = "vpb"
    logo = brands.logo_path(brand)
    if logo:
        idx = inputs.count("-i")
        inputs += ["-i", logo]
        lw = _even(OUT_W * brand["logo_size"] / 100)
        m = 40
        pos = {"top-left": (f"{m}", f"{m + 60}"), "top-right": (f"W-w-{m}", f"{m + 60}"),
               "bottom-left": (f"{m}", f"H-h-{m + 80}"), "bottom-right": (f"W-w-{m}", f"H-h-{m + 80}")}[brand["logo_position"]]
        chains.append(f"[{idx}:v]scale={lw}:-1,format=rgba,colorchannelmixer=aa={brand['logo_opacity']:.2f}[logo]")
        chains.append(f"[{last}][logo]overlay={pos[0]}:{pos[1]}[vlogo]")
        last = "vlogo"

    hook_styles, hook_events = (effects.hook_ass(mo["hook"], effects.hook_text(mo["hook"], title), OUT_W, OUT_H)
                                if mo else ([], []))
    if captions or hook_events:
        st = subtitles.resolve_style(style)
        blocks = subtitles.build_blocks(words, st["words_per_block"], st["max_chars"]) if captions else []
        ass = work / f"{out.stem}.ass"
        ass.write_text(subtitles.to_ass(blocks, OUT_W, OUT_H, st, hook_events, hook_styles), encoding="utf-8")
        chains.append(f"[{last}]{ffmpeg.ass_filter(ass, work)}[vout]")
        last = "vout"
        if captions:
            (work / f"{out.stem}.srt").write_text(subtitles.to_srt(blocks, st["uppercase"]), encoding="utf-8")

    a_map: list[str] = []
    lufs = float(brand["lufs"]) if brand else -14.0
    if info.get("has_audio"):
        # fades curtinhos no audio: sem "clique" no inicio e o fim nao corta seco no meio da palavra
        fo = max(0.0, dur - 0.18)
        evs = [e for e in story_events if sfx.path(e["sound"])]
        chains.append(f"[0:a]loudnorm=I={lufs:g}:TP=-1.5:LRA=11,aresample=48000,"
                      f"afade=t=in:st=0:d=0.04,afade=t=out:st={fo:.3f}:d=0.18[{'avoz' if evs else 'aout'}]")
        if evs:   # efeitos sonoros nos momentos do roteiro (itens, numeros, gancho)
            labels = ["[avoz]"]
            for i, ev in enumerate(evs):
                k = inputs.count("-i")
                inputs += ["-i", str(sfx.path(ev["sound"]))]
                d = int(ev["t"] * 1000)
                chains.append(f"[{k}:a]aresample=48000,aformat=channel_layouts=stereo,volume={ev['vol']:.3f},"
                              f"adelay={d}|{d}[sx{i}]")
                labels.append(f"[sx{i}]")
            chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0:dropout_transition=0,"
                          "alimiter=limit=0.89:level=false[aout]")
        a_map = ["-map", "[aout]"]
    script = work / f"{out.stem}.filter"
    script.write_text(";\n".join(chains), encoding="utf-8")
    cmd = ffmpeg.ffmpeg_cmd(*inputs, *ffmpeg.filter_script_args(script.name), "-map", f"[{last}]", *a_map,
                            "-sn", "-t", f"{dur:.3f}", *ffmpeg.encode_args("high"), out.name)
    base = track_share + (0.25 if heavy else 0)
    ffmpeg.run_with_progress(cmd, dur, lambda p: prog(base + (1 - base) * p), cwd=work)
    if heavy:
        shutil.rmtree(work / f"{out.stem}_motion", ignore_errors=True)
    thumb = ffmpeg.thumbnail(out, work / f"{out.stem}.jpg", at=min(1.5, dur / 2), width=360)
    return {"video": media.file_url(out), "thumb": media.file_url(thumb) if thumb else None,
            "srt": media.file_url(work / f"{out.stem}.srt") if captions else None,
            "mode": used_mode, "face_coverage": round(coverage, 2) if coverage is not None else None,
            "camera": camera, "warnings": warnings, "story": story, "content": content if layers else None,
            "sfx": len(story_events), "timeline": timeline,
            "scenes": scene_planner.summary(timeline) if timeline else None,
            "timeline_url": media.file_url(work / f"{out.stem}.timeline.json") if timeline else None}


def _get_media(ctx: JobContext, p: dict[str, Any], start: float, end: float) -> str:
    if p.get("media_id"):
        return p["media_id"]
    url = (p.get("url") or "").strip()
    if not url:
        raise ValueError("Informe um link ou envie um video.")
    media_id = media.new_media_id()
    d = media.media_dir(media_id)
    path, title = download(url, d, lambda v, m: ctx.progress(start + (end - start) * v, m))
    meta = media.register_file(path, title + ".mp4", media_id=media_id, source_url=url)
    return meta["id"]


def _render_cfg(p: dict[str, Any]) -> dict[str, Any]:
    """Template escolhido + ajustes da UI. Sem template: so o estilo de legenda (compativel com o antigo)."""
    if p.get("template"):
        cfg = templates.resolve(p["template"], p.get("style"), p.get("motion"), p.get("reframe"))
    else:
        cfg = {"caption": p.get("style"), "motion": p.get("motion"), "reframe": p.get("reframe", "auto"),
               "layers": [], "slot": None}
    cfg["graphics"] = {"layers": cfg.get("layers") or [], "slot": cfg.get("slot"), "content": p.get("content") or {},
                       "auto_content": p.get("auto_content", True), "online": bool(p.get("online_images"))}
    cfg["brand"] = brands.get(p.get("brand_id"))
    d = p.get("director") or {}
    if d.get("intensity") in scene_planner.INTENSITIES:
        tpl = templates.get(p["template"]) if p.get("template") else None
        cfg["graphics"]["director"] = {
            "enabled": True, "intensity": d["intensity"], "scenes": d.get("scenes") or None,
            "theme": theme.from_template({**(tpl or {}), "caption": cfg["caption"] or (tpl or {}).get("caption") or {}}),
        }
    return cfg


def _energy(src: Path, meta: dict[str, Any], out_dir: Path) -> tuple[Any, float] | None:
    """Energia da fala (RMS) do video inteiro: o Diretor prefere os momentos mais fortes."""
    if not meta.get("has_audio"):
        return None
    wav = out_dir / "energy.wav"
    try:
        ffmpeg.extract_audio(src, wav, sr=8000)
        energy, hop = highlights.audio_energy(wav)
        return [float(x) for x in energy], float(hop)
    except Exception:  # noqa: BLE001 - sem energia o Diretor usa so o texto
        return None
    finally:
        wav.unlink(missing_ok=True)


@register("clips")
def job_clips(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    ctx.progress(0.01, "Preparando video...")
    cfg = _render_cfg(p)
    media_id = _get_media(ctx, p, 0.01, 0.12)
    meta = media.get_meta(media_id)
    src = media.source_path(media_id)
    tr = ensure_transcript(media_id, p.get("model"), ctx.sub(0.12, 0.5, "Transcrevendo (faster-whisper)..."))

    ctx.progress(0.5, "Procurando momentos virais...")
    out_dir = media.output_dir("clips", ctx.job_id)
    wav = out_dir / "energy.wav"
    if meta.get("has_audio"):
        ffmpeg.extract_audio(src, wav, sr=8000)
        energy, hop = highlights.audio_energy(wav)
        wav.unlink(missing_ok=True)
    else:
        import numpy as np
        energy, hop = np.ones(1), 0.5
    if cfg["graphics"].get("director") and meta.get("has_audio"):
        cfg["graphics"]["energy"] = ([float(x) for x in energy], float(hop))
    found = highlights.find_highlights(tr, energy, hop, int(p.get("n_clips", 5)),
                                       float(p.get("min_dur", 20)), float(p.get("max_dur", 60)))
    if not found:
        raise RuntimeError("Nao encontrei fala suficiente no video para gerar cortes.")

    clean_box = None
    if p.get("remove_burned_subs", True) and p.get("captions", True):
        ctx.progress(0.51, "Procurando legenda queimada no video...")
        clean_box = burned_subs.detect(src)
    clips = []
    for i, h in enumerate(found, 1):
        lo = 0.52 + 0.46 * (i - 1) / len(found)
        hi = 0.52 + 0.46 * i / len(found)
        sub = ctx.sub(lo, hi, f"Renderizando corte {i}/{len(found)}...")
        end = min(h["end"], meta["duration"])
        r = render_clip(src, meta, tr, h["start"], end, out_dir / f"corte_{i:02d}.mp4", cfg["caption"],
                        cfg["reframe"], bool(p.get("captions", True)), sub, cfg["motion"], h.get("title", ""),
                        cfg["graphics"], cfg["brand"], clean_box, bool(p.get("sfx", True)))
        clips.append({**h, "end": end, **r, "index": i, "burned_subs": clean_box})
    (out_dir / "clips.json").write_text(json.dumps(clips, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"media_id": media_id, "clips": clips}


@register("clip_render")
def job_clip_render(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    """Re-renderiza um corte com inicio/fim/estilo ajustados na UI."""
    media_id = p["media_id"]
    meta = media.get_meta(media_id)
    tr = ensure_transcript(media_id, None, ctx.sub(0, 0.2, "Carregando transcricao..."))
    out_dir = media.output_dir("clips", ctx.job_id)
    start, end = float(p["start"]), min(float(p["end"]), meta["duration"])
    if end - start < 1:
        raise ValueError("O corte precisa ter pelo menos 1 segundo.")
    cfg = _render_cfg(p)
    src = media.source_path(media_id)
    clean_box = burned_subs.detect(src) if p.get("remove_burned_subs", True) and p.get("captions", True) else None
    if cfg["graphics"].get("director"):
        cfg["graphics"]["energy"] = _energy(src, meta, out_dir)
    r = render_clip(src, meta, tr, start, end, out_dir / "corte_editado.mp4",
                    cfg["caption"], cfg["reframe"], bool(p.get("captions", True)),
                    ctx.sub(0.2, 1.0, "Renderizando corte..."), cfg["motion"], p.get("title") or "",
                    cfg["graphics"], cfg["brand"], clean_box, bool(p.get("sfx", True)))
    return {"media_id": media_id, "start": start, "end": end, **r}
