"""Modulo 1: Cortes Automaticos (Viral Clips)."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core import ffmpeg, media, subtitles, templates
from ...core.download import download
from ...core.transcribe import words_in_range
from ...worker import JobContext, register
from ..captions import ensure_transcript
from . import effects, highlights, reframe

OUT_W, OUT_H = 1080, 1920


def render_clip(src: Path, info: dict[str, Any], transcript: dict[str, Any], start: float, end: float,
                out: Path, style: dict[str, Any] | None, mode: str = "auto", captions: bool = True,
                on_progress=None, motion: dict[str, Any] | None = None, title: str = "") -> dict[str, Any]:
    """Corta, enquadra em 9:16, aplica os motions do template, legenda e normaliza o audio."""
    work = out.parent
    dur = max(0.5, end - start)
    sw, sh = info["width"], info["height"]
    prog = on_progress or (lambda *_: None)
    vertical = sw / sh <= 9 / 16 + 0.02
    used_mode = "fit" if vertical else mode
    chains: list[str] = []
    coverage = None

    if not vertical and mode == "split":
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
    elif not vertical and mode in ("auto", "center"):
        crop_w = int(sh * 9 / 16) // 2 * 2
        cmd_file = work / f"{out.stem}.cmd"
        if mode == "auto":
            samples, _, _ = reframe.track_centers(src, start, end, on_progress=lambda p: prog(0.4 * p))
            times, centers, coverage = reframe.smooth_track(samples, dur)
            if coverage < 0.15:      # quase nenhum rosto: centraliza
                used_mode = "center"
                times, centers = times[:1], centers[:1] * 0 + 0.5
        else:
            import numpy as np
            times, centers = np.array([0.0]), np.array([0.5])
        cmd_file.write_text(reframe.sendcmd_script(times, centers, sw, crop_w), encoding="utf-8")
        x0 = reframe.initial_x(centers, sw, crop_w)
        chains.append(f"[0:v]sendcmd=f='{ffmpeg.filter_path(cmd_file, work)}',"
                      f"crop={crop_w}:{sh}:{x0}:0,scale={OUT_W}:{OUT_H}:flags=lanczos,setsar=1[vbase]")
    else:
        # "fit": video inteiro no meio, fundo desfocado (ou 9:16 nativo redimensionado)
        chains.append(
            f"[0:v]split[a][b];[a]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=increase,"
            f"crop={OUT_W}:{OUT_H},boxblur=30:3,eq=brightness=-0.08[bg];"
            f"[b]scale={OUT_W}:{OUT_H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1[vbase]")

    last = "vbase"
    words = words_in_range(transcript, start, end)
    mo = templates.normalize_motion(motion) if motion else None
    if mo:
        fps = float(info.get("fps") or 30) or 30
        fps = min(fps, 60)
        zev = effects.zoom_events(words, dur, mo["zoom"])
        fx = [f for f in (effects.zoom_filter(zev, OUT_W, OUT_H, fps),
                          effects.flash_filter(zev, dur, mo["transition"], mo["zoom"]["interval"])) if f]
        if fx:
            chains.append(f"[{last}]{','.join(fx)}[vfx]")
            last = "vfx"
        pb = effects.progress_chain(last, "vpb", dur, mo["progress_bar"], OUT_W, OUT_H, fps)
        if pb:
            chains.extend(pb)
            last = "vpb"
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
    if info.get("has_audio"):
        chains.append("[0:a]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")
        a_map = ["-map", "[aout]"]
    script = work / f"{out.stem}.filter"
    script.write_text(";\n".join(chains), encoding="utf-8")
    cmd = ffmpeg.ffmpeg_cmd("-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src,
                            *ffmpeg.filter_script_args(script.name), "-map", f"[{last}]", *a_map,
                            *ffmpeg.encode_args("high"), out.name)
    ffmpeg.run_with_progress(cmd, dur, lambda p: prog(0.4 + 0.6 * p), cwd=work)
    thumb = ffmpeg.thumbnail(out, work / f"{out.stem}.jpg", at=min(1.5, dur / 2), width=360)
    return {"video": media.file_url(out), "thumb": media.file_url(thumb) if thumb else None,
            "srt": media.file_url(work / f"{out.stem}.srt") if captions else None,
            "mode": used_mode, "face_coverage": round(coverage, 2) if coverage is not None else None}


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
        return templates.resolve(p["template"], p.get("style"), p.get("motion"), p.get("reframe"))
    return {"caption": p.get("style"), "motion": p.get("motion"), "reframe": p.get("reframe", "auto")}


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
    found = highlights.find_highlights(tr, energy, hop, int(p.get("n_clips", 5)),
                                       float(p.get("min_dur", 20)), float(p.get("max_dur", 60)))
    if not found:
        raise RuntimeError("Nao encontrei fala suficiente no video para gerar cortes.")

    clips = []
    for i, h in enumerate(found, 1):
        lo = 0.52 + 0.46 * (i - 1) / len(found)
        hi = 0.52 + 0.46 * i / len(found)
        sub = ctx.sub(lo, hi, f"Renderizando corte {i}/{len(found)}...")
        end = min(h["end"], meta["duration"])
        r = render_clip(src, meta, tr, h["start"], end, out_dir / f"corte_{i:02d}.mp4", cfg["caption"],
                        cfg["reframe"], bool(p.get("captions", True)), sub, cfg["motion"], h.get("title", ""))
        clips.append({**h, "end": end, **r, "index": i})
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
    r = render_clip(media.source_path(media_id), meta, tr, start, end, out_dir / "corte_editado.mp4",
                    cfg["caption"], cfg["reframe"], bool(p.get("captions", True)),
                    ctx.sub(0.2, 1.0, "Renderizando corte..."), cfg["motion"], p.get("title") or "")
    return {"media_id": media_id, "start": start, "end": end, **r}
