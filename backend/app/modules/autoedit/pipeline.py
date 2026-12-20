"""Modulo 3: Edicao Automatica Completa (Auto-Editor).

Etapas: normalizar -> transcrever -> cortar silencios -> cor -> zooms/efeitos ->
titulos/legendas -> mix/master de audio -> render final em um unico passe de video.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ...core import audio_chain, ffmpeg, media, subtitles
from ...core.transcribe import all_words, remap_words
from ...worker import JobContext, register
from ..captions import ensure_transcript
from . import color, motion, silence

DEFAULTS: dict[str, Any] = {
    "silence": {"enabled": True, "threshold_db": "auto", "min_silence": 0.45, "padding": 0.12,
                "remove_fillers": False},
    "color": {"enabled": True, "strength": 1.0, "saturation": 1.12, "white_balance": 0.7,
              "temperature": 0.0, "lut": None},
    "motion": {"enabled": True, "jumpcut_zoom": True, "punch_in": True, "intensity": 1.0},
    "fx": {"vignette": True, "sharpen": True},
    "audio": dict(audio_chain.DEFAULT_AUDIO),
    "captions": {"enabled": False, "style": {"preset": "viral"}},
    "title": {"text": "", "duration": 3.0},
    "output": {"format": "original", "max_short_side": 1080, "fps": 30},
}


def merge_opts(opts: dict[str, Any] | None) -> dict[str, Any]:
    out = {}
    for k, v in DEFAULTS.items():
        user = (opts or {}).get(k) or {}
        out[k] = {**v, **{kk: vv for kk, vv in user.items() if vv is not None}} if isinstance(v, dict) else user
    return out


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
    need_words = o["silence"]["enabled"] or o["motion"]["punch_in"] or o["captions"]["enabled"]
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
    vf += geo
    if o["color"]["enabled"]:
        ctx.progress(0.45, "Analisando cor...")
        cfilter, cparams = color.build_filter(color.analyze(src), o["color"], out_dir)
        vf.append(cfilter)
        report["color"] = cparams

    # 6. motion + acabamento
    if o["motion"]["enabled"]:
        plan = motion.zoom_plan(out_segments, words_out, new_duration, float(o["motion"]["intensity"]),
                                bool(o["motion"]["jumpcut_zoom"]), bool(o["motion"]["punch_in"]))
        zp = motion.zoompan_filter(plan, ow, oh, fps)
        if zp:
            vf.append(zp)
        report["zooms"] = len(plan)
        # momentos usados pela area YouTube para encaixar efeitos sonoros
        report["zoom_times"] = [round(z["s"], 3) for z in plan if z.get("ramp", 0) > 0]
        report["jumpcut_times"] = [round(z["s"], 3) for z in plan if not z.get("ramp")]
    vf += motion.finishing_filters(bool(o["fx"]["vignette"]), bool(o["fx"]["sharpen"]))

    # 7. titulo + legendas (um unico .ass)
    blocks: list[dict[str, Any]] = []
    style = subtitles.resolve_style(o["captions"].get("style"))
    if o["captions"]["enabled"] and words_out:
        blocks = subtitles.build_blocks(words_out, style["words_per_block"], style["max_chars"])
    extra = []
    title = (o["title"].get("text") or "").strip()
    if title:
        extra.append(subtitles.title_event(title, 0.2, 0.2 + float(o["title"].get("duration") or 3)))
    if blocks or extra:
        ass = out_dir / "legendas.ass"
        ass.write_text(subtitles.to_ass(blocks, ow, oh, style, extra), encoding="utf-8")
        vf.append(ffmpeg.ass_filter(ass, out_dir))
        if blocks:
            (out_dir / "legendas.srt").write_text(subtitles.to_srt(blocks, style["uppercase"]), encoding="utf-8")

    # 8. render final
    script = out_dir / "video.filter"
    graph = "[0:v]" + ",\n".join(vf) + "[v]"
    if audio_filter:
        graph += f";\n[1:a]{audio_filter},aresample=48000[a]"
    script.write_text(graph, encoding="utf-8")
    inputs = ["-i", str(src)]
    maps = ["-map", "[v]"]
    if meta.get("has_audio"):
        inputs += ["-i", cut_wav.name]
        maps += ["-map", "[a]" if audio_filter else "1:a"]
    name = ffmpeg.safe_name(Path(meta["name"]).stem) + "_editado.mp4"
    cmd = ffmpeg.ffmpeg_cmd(*inputs, *ffmpeg.filter_script_args(script.name), *maps,
                            "-t", f"{new_duration:.3f}", *ffmpeg.encode_args("high"), name)
    ffmpeg.run_with_progress(cmd, new_duration, ctx.sub(0.5, 0.99, "Renderizando video final..."), cwd=out_dir)
    cut_wav.unlink(missing_ok=True)
    out = out_dir / name
    thumb = ffmpeg.thumbnail(out, out_dir / "thumb.jpg", at=min(2.0, new_duration / 2))
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"media_id": media_id, "video": media.file_url(out),
            "thumb": media.file_url(thumb) if thumb else None,
            "srt": media.file_url(out_dir / "legendas.srt") if blocks else None,
            "report": report, "options": o}
