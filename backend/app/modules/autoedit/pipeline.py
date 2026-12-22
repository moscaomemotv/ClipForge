"""Modulo 3: Edicao Automatica Completa (Auto-Editor).

Etapas: normalizar -> transcrever -> cortar silencios -> cor -> zooms/efeitos ->
b-roll/efeitos pela fala -> titulos/legendas -> mix/master de audio -> render final em um unico passe de video.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core import audio_chain, burned_subs, ffmpeg, media, sfx, subtitles
from ...core.transcribe import all_words, remap_words
from ...worker import JobContext, register
from ..captions import ensure_transcript
from . import broll, color, motion, silence

DEFAULTS: dict[str, Any] = {
    "silence": {"enabled": True, "threshold_db": "auto", "min_silence": 0.45, "padding": 0.12,
                "remove_fillers": True},
    "color": {"enabled": True, "strength": 1.0, "saturation": 1.06, "white_balance": 0.5,
              "temperature": 0.0, "lut": None},
    "motion": {"enabled": True, "jumpcut_zoom": True, "punch_in": True, "intensity": 1.0},
    "fx": {"vignette": False, "sharpen": True},
    "audio": dict(audio_chain.DEFAULT_AUDIO),
    "captions": {"enabled": True, "style": {"preset": "viral"}},
    "broll": dict(broll.DEFAULTS),   # imagens, motions e efeitos sonoros escolhidos pela fala
    "music": {"enabled": False, "mood": "calmo", "file": None, "volume": 0.14, "duck": 0.4},
    "title": {"text": "", "duration": 3.0},
    "output": {"format": "original", "max_short_side": 1080, "fps": 30},
}


def merge_opts(opts: dict[str, Any] | None) -> dict[str, Any]:
    out = {}
    for k, v in DEFAULTS.items():
        user = (opts or {}).get(k) or {}
        out[k] = {**v, **{kk: vv for kk, vv in user.items() if vv is not None}} if isinstance(v, dict) else user
    return out


def zoom_sounds(events: list[dict[str, Any]], zooms: list[float], volume: float, gap: float = 3.0) -> list[dict[str, Any]]:
    """Som leve nos zooms de enfase que nao ficam perto de outro efeito."""
    out = list(events)
    for t in zooms:
        if all(abs(t - e["t"]) >= gap for e in out):
            s = "swipe" if (len(out) - len(events)) % 2 == 0 else "pop"
            out.append({"t": round(max(0.0, t - (0.12 if s == "swipe" else 0.0)), 3), "sound": s,
                        "vol": round(volume * 0.7, 3), "topic": "zoom"})
    return sorted(out, key=lambda e: e["t"])


def _even(x: float) -> int:
    return max(2, int(round(x / 2)) * 2)


@register("autoedit")
def job_autoedit(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    media_id = p["media_id"]
    o = merge_opts(p.get("options"))
    meta = media.get_meta(media_id)
    src = media.source_path(media_id)
    out_dir = media.output_dir("autoedit", ctx.job_id)
    duration = meta["duration"]
    fps = float(o["output"].get("fps") or 30)
    if fps <= 0:
        fps = min(60.0, meta.get("fps") or 30.0)
    report: dict[str, Any] = {"input_duration": round(duration, 2)}

    # 1. transcricao (usada para cortes seguros, zooms de enfase e legendas)
    need_words = (o["silence"]["enabled"] or o["motion"]["punch_in"] or o["captions"]["enabled"]
                  or o["broll"]["enabled"])
    words: list[dict[str, Any]] = []
    if need_words and meta.get("has_audio"):
        tr = ensure_transcript(media_id, p.get("model"), ctx.sub(0.02, 0.35, "Transcrevendo (faster-whisper)..."))
        words = all_words(tr)

    # 2. silencios
    ctx.progress(0.36, "Detectando silencios...")
    full_wav = out_dir / "full.wav"
    segments = [(0.0, duration)]
    if meta.get("has_audio"):
        ffmpeg.run(ffmpeg.ffmpeg_cmd("-hide_banner", "-nostdin", "-y", "-i", src, "-vn", "-ac", "2",
                                     "-ar", "48000", "-c:a", "pcm_s16le", full_wav))
        if o["silence"]["enabled"]:
            data, sr = silence.read_wav(full_wav)
            mask, frame, thr = silence.speech_mask(data, sr, threshold_db=o["silence"]["threshold_db"])
            segments = silence.keep_segments(mask, frame, duration, words, float(o["silence"]["min_silence"]),
                                             float(o["silence"]["padding"]),
                                             remove_fillers=bool(o["silence"]["remove_fillers"]))
            report["silence_threshold_db"] = round(thr, 1)
            del data
    segments = silence.snap(segments, fps, duration)
    out_segments, acc = [], 0.0
    for a, b in segments:
        out_segments.append((acc, acc + b - a))
        acc += b - a
    new_duration = acc
    report["cut_times"] = [round(a, 3) for a, _ in out_segments[1:]]
    report["segments"] = [[round(a, 3), round(b, 3)] for a, b in segments]
    report.update(output_duration=round(new_duration, 2), cuts=max(0, len(segments) - 1),
                  removed_seconds=round(duration - new_duration, 2))
    if words and o["silence"]["enabled"] and o["silence"]["remove_fillers"]:
        words = [w for w in silence.mark_fillers(words) if not w["filler"]]      # nem na legenda
    words_out = remap_words(words, segments) if words else []

    # 3. audio: corte com micro-fades + cadeia de master + loudnorm 2 passes
    audio_filter = ""
    cut_wav = out_dir / "cut.wav"
    if meta.get("has_audio"):
        ctx.progress(0.4, "Cortando e masterizando audio...")
        silence.cut_audio(full_wav, cut_wav, segments)
        full_wav.unlink(missing_ok=True)
        a = audio_chain.resolve(o["audio"])
        chain = audio_chain.chain(a)
        if a["enabled"]:
            measured = ffmpeg.measure_loudnorm(cut_wav, chain, float(a["loudness"]), float(a["true_peak"]))
            audio_filter = ",".join(x for x in (chain, ffmpeg.loudnorm_filter(
                measured, float(a["loudness"]), float(a["true_peak"]))) if x)
            report["loudness_in"] = measured.get("input_i") if measured else None
        report["audio_target_lufs"] = a["loudness"] if a["enabled"] else None

    # 4. geometria de saida
    sw, sh = meta["width"], meta["height"]
    vertical_out = o["output"].get("format") == "vertical"
    if vertical_out and sw / sh > 9 / 16 + 0.02:
        cw = _even(sh * 9 / 16)
        geo = [f"crop={cw}:{sh}:(iw-{cw})/2:0"]
        sw = cw
    else:
        geo = []
    short = min(sw, sh)
    lim = int(o["output"].get("max_short_side") or 1080)
    k = min(1.0, lim / short)
    ow, oh = _even(sw * k), _even(sh * k)
    geo.append(f"scale={ow}:{oh}:flags=lanczos,setsar=1")

    # 5. cor
    vf: list[str] = [f"setpts=PTS-STARTPTS,fps={fps:g}"]
    if len(segments) > 1 or segments[0] != (0.0, round(duration * fps) / fps):
        vf += [f"select='{silence.select_expr(segments, fps)}'", f"setpts=N/({fps:g}*TB)"]
    # legenda queimada no video original: some antes de tudo (so fica a nossa)
    if o["captions"]["enabled"] and o["captions"].get("remove_burned", True):
        box = burned_subs.detect(src)
        if box:
            vf.insert(0, burned_subs.clean_filter(box))
            report["burned_subs_removed"] = box
    vf += geo
    if o["color"]["enabled"]:
        ctx.progress(0.45, "Analisando cor...")
        cfilter, cparams = color.build_filter(color.analyze(src), o["color"], out_dir)
        vf.append(cfilter)
        report["color"] = cparams

    # 6. b-roll pela fala: o que e dito decide imagem, motion e efeito sonoro (no tempo da palavra)
    title = (o["title"].get("text") or "").strip()
    b_events: list[dict[str, Any]] = []
    t_render = 0.5
    b_cfg = dict(o["broll"])
    if b_cfg.get("enabled") and words_out:
        if title:
            b_cfg["avoid_until"] = max(float(b_cfg.get("avoid_until") or 0), 0.4 + float(o["title"].get("duration") or 3))
        plan_b = broll.plan(words_out, new_duration, b_cfg)
        ai = bool(b_cfg.get("ai") and b_cfg.get("visual", True))
        if ai:
            plan_b = broll.plan_figures(words_out, new_duration, b_cfg, plan_b)
        b_cfg["notes"] = notes = []
        b_events = broll.prepare(plan_b, b_cfg, out_dir, ow, oh,
                                 ctx.sub(0.455, 0.8 if ai else 0.495, "Escolhendo figuras pela fala"))
        report["notes"] = notes
        t_render = 0.8 if ai else 0.5
        report["broll"] = broll.public_events(b_events)
        report["broll_sfx"] = broll.sfx_events(b_events, float(b_cfg.get("volume") or 0.55)) if b_cfg.get("sfx") else []

    # 7. motion + acabamento
    plan: list[dict[str, float]] = []
    if o["motion"]["enabled"]:
        plan = motion.zoom_plan(out_segments, words_out, new_duration, float(o["motion"]["intensity"]),
                                bool(o["motion"]["jumpcut_zoom"]), bool(o["motion"]["punch_in"]))
        report["zooms"] = len(plan)
        # momentos usados pela area YouTube para encaixar efeitos sonoros
        report["zoom_times"] = [round(z["s"], 3) for z in plan if z.get("ramp", 0) > 0]
        report["jumpcut_times"] = [round(z["s"], 3) for z in plan if not z.get("ramp")]
    b_zooms, b_shakes = broll.motion_entries(b_events, new_duration, float(o["motion"].get("intensity") or 1)) \
        if b_events else ([], [])
    if b_cfg.get("enabled") and b_cfg.get("sfx") and not p.get("external_sfx"):
        report["broll_sfx"] = zoom_sounds(report.get("broll_sfx") or [], report.get("zoom_times") or [],
                                          float(b_cfg.get("volume") or 0.55))
    zp = motion.zoompan_filter(plan + b_zooms, ow, oh, fps, b_shakes)
    if zp:
        vf.append(zp)
    if b_zooms:
        report["zooms"] = report.get("zooms", 0) + len(b_zooms)
    vf += motion.finishing_filters(bool(o["fx"]["vignette"]), bool(o["fx"]["sharpen"]))

    # 8. titulo + legendas (um unico .ass), por cima do b-roll
    post: list[str] = []
    blocks: list[dict[str, Any]] = []
    style = subtitles.resolve_style(o["captions"].get("style"))
    if o["captions"]["enabled"] and words_out:
        blocks = subtitles.build_blocks(words_out, style["words_per_block"], style["max_chars"])
    extra = []
    if title:
        extra.append(subtitles.title_event(title, 0.2, 0.2 + float(o["title"].get("duration") or 3)))
    if blocks or extra:
        ass = out_dir / "legendas.ass"
        ass.write_text(subtitles.to_ass(blocks, ow, oh, style, extra), encoding="utf-8")
        post.append(ffmpeg.ass_filter(ass, out_dir))
        if blocks:
            (out_dir / "legendas.srt").write_text(subtitles.to_srt(blocks, style["uppercase"]), encoding="utf-8")

    # 9. render final
    script = out_dir / "video.filter"
    inputs = ["-i", str(src)]
    maps = ["-map", "[v]"]
    if meta.get("has_audio"):
        inputs += ["-i", cut_wav.name]
    n_in = len(inputs) // 2
    if any(e.get("input") for e in b_events):          # so sons/motions: nada para sobrepor
        b_args, b_parts, last = broll.overlay_graph(b_events, "[base]", n_in, ow, oh, fps)
        inputs += b_args
        n_in += sum(1 for a in b_args if a == "-i")
        graph = "[0:v]" + ",\n".join(vf) + "[base];\n" + ";\n".join(b_parts) + ";\n" \
            + f"{last}{','.join(post) or 'null'}[v]"
    else:
        graph = "[0:v]" + ",\n".join(vf + post) + "[v]"
    # efeitos sonoros do b-roll (a area YouTube mistura os dela no passe de audio proprio)
    b_sfx = [] if p.get("external_sfx") else [e for e in report.get("broll_sfx", []) if sfx.path(e["sound"])]
    if meta.get("has_audio"):
        if b_sfx:
            graph += f";\n[1:a]{audio_filter or 'anull'},aresample=48000[voz]"
            labels = ["[voz]"]
            for i, ev in enumerate(b_sfx):
                inputs += ["-i", str(sfx.path(ev["sound"]))]
                d = int(ev["t"] * 1000)
                graph += (f";\n[{n_in}:a]aresample=48000,aformat=channel_layouts=stereo,volume={ev['vol']:.3f},"
                          f"adelay={d}|{d}[fx{i}]")
                labels.append(f"[fx{i}]")
                n_in += 1
            graph += (f";\n{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0:dropout_transition=0,"
                      "alimiter=limit=0.89:level=false[a]")
            maps += ["-map", "[a]"]
            report["sfx"] = len(b_sfx)
        elif audio_filter:
            graph += f";\n[1:a]{audio_filter},aresample=48000[a]"
            maps += ["-map", "[a]"]
        else:
            maps += ["-map", "1:a"]
    script.write_text(graph, encoding="utf-8")
    name = ffmpeg.safe_name(Path(meta["name"]).stem) + "_editado.mp4"
    cmd = ffmpeg.ffmpeg_cmd(*inputs, *ffmpeg.filter_script_args(script.name), *maps,
                            "-sn", "-t", f"{new_duration:.3f}", *ffmpeg.encode_args("high"), name)
    ffmpeg.run_with_progress(cmd, new_duration, ctx.sub(t_render, 0.97, "Renderizando video final..."), cwd=out_dir)
    cut_wav.unlink(missing_ok=True)
    out = out_dir / name
    if o["music"]["enabled"] and meta.get("has_audio") and not p.get("external_sfx"):
        from ..youtube import pipeline as ytp       # la dentro: a area YouTube importa este modulo

        track = ytp.pick_music(o["music"].get("mood") or "calmo", o["music"].get("file"), len(words))
        if track:
            mixed = out_dir / "_com_trilha.mp4"
            ytp.mix_audio(out, mixed, [], track, o["music"], None, 0.0, new_duration,
                          ctx.sub(0.97, 0.99, "Colocando a trilha de fundo..."))
            mixed.replace(out)
            report["music"] = track.name
    thumb = ffmpeg.thumbnail(out, out_dir / "thumb.jpg", at=min(2.0, new_duration / 2))
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"media_id": media_id, "video": media.file_url(out),
            "thumb": media.file_url(thumb) if thumb else None,
            "srt": media.file_url(out_dir / "legendas.srt") if blocks else None,
            "report": report, "options": o}
