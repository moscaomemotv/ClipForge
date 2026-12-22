"""Modulo 2: Legendagem Automatica."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..core import ffmpeg, media, subtitles
from ..core.transcribe import all_words, transcribe
from ..worker import JobContext, register


def transcript_path(media_id: str) -> Path:
    return media.media_dir(media_id) / "transcript.json"


def captions_path(media_id: str) -> Path:
    return media.media_dir(media_id) / "captions.json"


def load_transcript(media_id: str) -> dict[str, Any] | None:
    p = transcript_path(media_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def ensure_transcript(media_id: str, model: str | None, on_progress, initial_prompt: str | None = None,
                      force: bool = False) -> dict[str, Any]:
    tr = None if force else load_transcript(media_id)
    if tr and (not model or model in (tr.get("model"), tr.get("requested"))):
        on_progress(1.0)
        return tr
    src = media.source_path(media_id)
    wav = media.media_dir(media_id) / "audio16k.wav"
    ffmpeg.extract_audio(src, wav)
    tr = transcribe(wav, model_size=model, initial_prompt=initial_prompt, on_progress=on_progress)
    transcript_path(media_id).write_text(json.dumps(tr, ensure_ascii=False), encoding="utf-8")
    wav.unlink(missing_ok=True)
    return tr


def load_captions(media_id: str) -> dict[str, Any] | None:
    p = captions_path(media_id)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def save_captions(media_id: str, blocks: list[dict[str, Any]], style: dict[str, Any]) -> dict[str, Any]:
    data = {"style": subtitles.resolve_style(style), "blocks": subtitles.normalize_blocks(blocks)}
    captions_path(media_id).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def default_captions(media_id: str, style: dict[str, Any] | None = None) -> dict[str, Any]:
    tr = load_transcript(media_id)
    if not tr:
        raise FileNotFoundError("Transcreva o video primeiro.")
    st = subtitles.resolve_style(style)
    blocks = subtitles.build_blocks(all_words(tr), st["words_per_block"], st["max_chars"])
    return save_captions(media_id, blocks, st)


@register("transcribe")
def job_transcribe(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    media_id = p["media_id"]
    ctx.progress(0.02, "Extraindo audio...")
    tr = ensure_transcript(media_id, p.get("model"), ctx.sub(0.05, 0.6 if p.get("render") else 0.95, "Transcrevendo..."),
                           p.get("initial_prompt"), force=bool(p.get("force")))
    caps = default_captions(media_id, p.get("style"))
    n_words = len(all_words(tr))
    out = {"media_id": media_id, "words": n_words, "blocks": len(caps["blocks"]),
           "model": tr.get("model"), "elapsed": tr.get("elapsed")}
    if p.get("render") and caps["blocks"]:       # automatico: ja entrega o video legendado
        out.update(render_captions(ctx, media_id, caps, 0.6))
    return out


def burn(src: Path, out: Path, blocks: list[dict[str, Any]], style: dict[str, Any], width: int, height: int,
         duration: float, on_progress, extra_vf: str = "", quality: str = "high") -> Path:
    work = out.parent
    ass = work / (out.stem + ".ass")
    ass.write_text(subtitles.to_ass(blocks, width, height, style), encoding="utf-8")
    vf = ",".join(x for x in (extra_vf, ffmpeg.ass_filter(ass, work)) if x)
    cmd = ffmpeg.ffmpeg_cmd("-i", src, "-vf", vf, *ffmpeg.encode_args(quality), out.name)
    ffmpeg.run_with_progress(cmd, duration, on_progress, cwd=work)
    return out


@register("captions_render")
def job_captions_render(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    media_id = p["media_id"]
    if p.get("blocks") is not None:
        caps = save_captions(media_id, p["blocks"], p.get("style") or {})
    else:
        caps = load_captions(media_id) or default_captions(media_id, p.get("style"))
    return render_captions(ctx, media_id, caps)


def render_captions(ctx: JobContext, media_id: str, caps: dict[str, Any], start: float = 0.02) -> dict[str, Any]:
    meta = media.get_meta(media_id)
    out_dir = media.output_dir("captions", ctx.job_id)
    name = ffmpeg.safe_name(Path(meta["name"]).stem) + "_legendado.mp4"
    out = out_dir / name
    ctx.progress(start, "Renderizando legenda no video...")
    burn(media.source_path(media_id), out, caps["blocks"], caps["style"], meta["width"], meta["height"],
         meta["duration"], ctx.sub(start, 0.98, "Renderizando legenda no video..."))
    for fmt in ("srt", "vtt"):
        (out_dir / f"{out.stem}.{fmt}").write_text(export_text(caps, fmt), encoding="utf-8")
    return {"video": media.file_url(out), "srt": media.file_url(out_dir / f"{out.stem}.srt"),
            "vtt": media.file_url(out_dir / f"{out.stem}.vtt"), "ass": media.file_url(out_dir / f"{out.stem}.ass")}


def export_text(caps: dict[str, Any], fmt: str, width: int = 1080, height: int = 1920) -> str:
    upper = bool(caps["style"].get("uppercase"))
    if fmt == "srt":
        return subtitles.to_srt(caps["blocks"], upper)
    if fmt == "vtt":
        return subtitles.to_vtt(caps["blocks"], upper)
    if fmt == "ass":
        return subtitles.to_ass(caps["blocks"], width, height, caps["style"])
    raise ValueError("Formato invalido (use srt, vtt ou ass)")
