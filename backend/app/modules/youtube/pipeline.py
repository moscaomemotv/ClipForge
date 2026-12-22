"""Area YouTube: edicao automatica completa no estilo do video + efeitos sonoros + trilha +
narracao com IA + thumbnails virais + texto do post (titulo, descricao com capitulos, tags).

Reaproveita o Auto-Editor (cortes, cor, zooms, voz) e depois faz um passe so de audio
(o video e copiado sem re-encode): efeitos nos zooms/cortes, musica com ducking e narracao.
"""
from __future__ import annotations

import copy
import json
import random
from pathlib import Path
from typing import Any

from ... import config
from ...core import ffmpeg, media, sfx
from ...core import music as musicgen
from ...core.transcribe import all_words, remap_words
from ...worker import JobContext, SubProgress, register
from ..autoedit import pipeline as ae
from ..captions import ensure_transcript, load_transcript
from . import styles, thumbnail, voice

MUSIC_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
MAX_SFX = 45


class _Scaled:
    """Contexto de job que mapeia 0..1 de uma etapa para [lo, hi] do job inteiro."""

    def __init__(self, ctx: JobContext, lo: float, hi: float):
        self.ctx, self.lo, self.hi, self.job_id = ctx, lo, hi, ctx.job_id

    def progress(self, v: float, message: str | None = None) -> None:
        self.ctx.progress(self.lo + (self.hi - self.lo) * max(0.0, min(1.0, v)), message)

    def sub(self, a: float, b: float, prefix: str | None = None) -> SubProgress:
        return SubProgress(self, a, b, prefix)  # type: ignore[arg-type]


# ------------------------------------------------------------------ musica

def list_music() -> list[str]:
    if not config.MUSIC_DIR.exists():
        return []
    return sorted(str(p.relative_to(config.MUSIC_DIR)).replace("\\", "/")
                  for p in config.MUSIC_DIR.rglob("*") if p.suffix.lower() in MUSIC_EXTS)


def pick_music(mood: str, wanted: str | None, seed: int) -> Path | None:
    if wanted:
        p = (config.MUSIC_DIR / wanted).resolve()
        if config.MUSIC_DIR.resolve() in p.parents and p.is_file():
            return p
    def tracks(d: Path) -> list[Path]:
        return [p for p in d.glob("*") if p.suffix.lower() in MUSIC_EXTS] if d.is_dir() else []

    # as musicas da pessoa vem antes das trilhas que o app cria
    pool = [p for p in tracks(config.MUSIC_DIR / mood) if not p.name.startswith("clipforge-")] if mood else []
    pool = pool or tracks(config.MUSIC_DIR)
    if not pool:
        musicgen.ensure_music()
        pool = tracks(musicgen.folder(mood))
    return random.Random(seed).choice(sorted(pool)) if pool else None


# ------------------------------------------------------------------ efeitos sonoros

OFFSETS = {"whoosh": -0.32, "swipe": -0.12, "riser": 0.0}   # pico do som cai no inicio do zoom


def plan_sfx(report: dict[str, Any], st: dict[str, Any], user: dict[str, Any]) -> list[dict[str, Any]]:
    cfg = {**st.get("sfx", {}), **{k: v for k, v in (user or {}).items() if v is not None}}
    if not cfg.get("enabled", True):
        return []
    density = float(cfg.get("density", 0.5))
    vol = float(cfg.get("volume", 0.5))
    dur = float(report.get("output_duration") or 0)
    available = set(sfx.list_sfx())
    events: list[dict[str, Any]] = []
    if cfg.get("intro") and cfg["intro"] in available:
        events.append({"t": 0.05 if cfg["intro"] != "riser" else 0.0, "sound": cfg["intro"], "vol": vol * 0.9})

    def add_series(times: list[float], sounds: list[str], dens: float, gap: float, vmul: float) -> None:
        sounds = [s for s in sounds if s in available]
        if not sounds or dens <= 0:
            return
        acc, last, k = 0.0, -99.0, 0
        for t in times:
            acc += dens
            if acc < 1.0 or t - last < gap or t < 1.2 or t > dur - 0.4:
                continue
            acc -= 1.0
            snd = sounds[k % len(sounds)]
            k += 1
            events.append({"t": max(0.0, t + OFFSETS.get(snd, 0.0)), "sound": snd, "vol": vol * vmul})
            last = t

    # sons escolhidos pela fala (b-roll): tem prioridade, e os genericos nao encostam neles
    semantic = [{**e, "vol": e["vol"] * vol / 0.5} for e in (report.get("broll_sfx") or []) if e["sound"] in available]
    busy = [e["t"] for e in semantic]
    zoom_t = [t for t in report.get("zoom_times") or [] if all(abs(t - b) > 1.5 for b in busy)]
    cut_t = [t for t in report.get("cut_times") or [] if all(abs(t - b) > 1.5 for b in busy)]
    add_series(zoom_t, cfg.get("zoom") or [], max(density, 0.0), 2.5, 1.0)
    add_series(cut_t, cfg.get("cut") or [], density * 0.4, 7.0, 0.55)
    generic = sorted(events, key=lambda e: e["t"])[: max(0, MAX_SFX - len(semantic))]
    return sorted(semantic + generic, key=lambda e: e["t"])


def mix_audio(video: Path, out: Path, events: list[dict[str, Any]], music: Path | None, music_cfg: dict[str, Any],
              narration: Path | None, narration_at: float, duration: float, on_progress=None) -> None:
    """Mistura voz + efeitos + trilha (com ducking) + narracao; o video e copiado."""
    inputs: list[str] = ["-i", str(video)]
    parts: list[str] = []
    labels: list[str] = []
    n = 1
    has_nar = narration is not None
    parts.append("[0:a]aresample=48000,asplit=2[voz][voz_sc]" if music else "[0:a]aresample=48000[voz]")
    if has_nar:
        inputs += ["-i", str(narration)]
        d = int(narration_at * 1000)
        parts.append(f"[{n}:a]aresample=48000,adelay={d}|{d},apad,asplit=2[nar][nar_sc]")
        parts.append("[voz][nar_sc]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[voz_d]")
        labels += ["[voz_d]", "[nar]"]
        n += 1
    else:
        labels.append("[voz]")
    for i, ev in enumerate(events):
        p = sfx.path(ev["sound"])
        if not p:
            continue
        inputs += ["-i", str(p)]
        d = int(ev["t"] * 1000)
        parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={ev['vol']:.3f},adelay={d}|{d}[s{i}]")
        labels.append(f"[s{i}]")
        n += 1
    if music:
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        mv = float(music_cfg.get("volume", 0.1))
        fade_out = max(0.0, duration - 3)
        parts.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration:.3f},"
                     f"volume={mv:.3f},afade=t=in:d=1.5,afade=t=out:st={fade_out:.3f}:d=3[mus]")
        # ducking: a trilha abaixa sozinha quando tem fala
        ratio = 4 + 12 * (1 - float(music_cfg.get("duck", 0.3)))
        parts.append(f"[mus][voz_sc]sidechaincompress=threshold=0.025:ratio={ratio:.1f}:attack=30:release=450[mus_d]")
        labels.append("[mus_d]")
        n += 1
    parts.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=first:normalize=0:dropout_transition=0,"
                 "alimiter=limit=0.89:level=false[a]")
    script = out.with_suffix(".mix.filter")
    script.write_text(";\n".join(parts), encoding="utf-8")
    cmd = ffmpeg.ffmpeg_cmd(*inputs, *ffmpeg.filter_script_args(script.name), "-map", "0:v", "-map", "[a]",
                            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.3f}",
                            "-movflags", "+faststart", out.name)
    ffmpeg.run_with_progress(cmd, duration, on_progress, cwd=out.parent)


# ------------------------------------------------------------------ texto do post

def chapters(words: list[dict[str, Any]], duration: float) -> list[dict[str, Any]]:
    """Capitulos para a descricao (YouTube exige 00:00, >= 3 capitulos de >= 10 s)."""
    if duration < 90 or not words:
        return []
    n = max(3, min(10, int(duration // 90)))
    step = duration / n
    out = []
    for i in range(n):
        a, b = i * step, (i + 1) * step
        span = [w for w in words if a <= w["s"] < b]
        kws = thumbnail.keywords(span, 2)
        name = " ".join(k.capitalize() for k in kws) or f"Parte {i + 1}"
        out.append({"t": 0.0 if i == 0 else round(a), "title": "Introdução" if i == 0 else name})
    return out


def _ts(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def post_text(title: str, words: list[dict[str, Any]], duration: float, style_id: str) -> dict[str, Any]:
    kws = thumbnail.keywords(words, 6)
    k0 = (kws[0] if kws else "isso").capitalize()
    titles = [t for t in [title.strip()] if t] + [
        f"{k0}: o que ninguém te conta", f"Eu testei {k0.lower()} e olha no que deu", f"A verdade sobre {k0.lower()}"]
    caps = chapters(words, duration)
    desc = []
    if words:
        first = " ".join(w["w"] for w in words[:40]).strip()
        desc.append(first[:260] + ("..." if len(first) > 260 else ""))
    if caps:
        desc += ["", "Capítulos:"] + [f"{_ts(c['t'])} {c['title']}" for c in caps]
    tags = list(dict.fromkeys(kws + [style_id]))
    desc += ["", " ".join("#" + t.replace(" ", "") for t in tags[:5])]
    return {"titles": titles[:4], "description": "\n".join(desc).strip(), "tags": tags, "chapters": caps}


# ------------------------------------------------------------------ jobs

@register("youtube_edit")
def job_youtube_edit(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    media_id = p["media_id"]
    meta = media.get_meta(media_id)
    src = media.source_path(media_id)
    notes: list[str] = []

    # 1. estilo (auto = pela fala)
    style_id = p.get("style") or "auto"
    detected = None
    words: list[dict[str, Any]] = []
    if meta.get("has_audio"):
        tr = ensure_transcript(media_id, p.get("model"), ctx.sub(0.0, 0.25, "Transcrevendo (faster-whisper)..."))
        words = all_words(tr)
    if style_id == "auto":
        style_id, detected = styles.detect_style(words, meta["duration"])
        ctx.progress(0.26, f"Estilo detectado: {styles.STYLES[style_id]['label']}")
    st = styles.resolve(style_id, p.get("style_overrides"))

    # 2. auto-editor com as opcoes do estilo + tratamento de voz
    opts = copy.deepcopy(st.get("autoedit", {}))
    voice_id = p.get("voice") or st.get("voice", "natural")
    opts.setdefault("audio", {}).update(styles.VOICE_PRESETS.get(voice_id, styles.VOICE_PRESETS["natural"])["audio"])
    for k, v in (p.get("options") or {}).items():   # ajustes finos da interface
        if isinstance(v, dict):
            opts[k] = {**opts.get(k, {}), **v}
    if p.get("broll"):                                # imagens/motions/sons pela fala
        opts["broll"] = {**opts.get("broll", {}), **{k: v for k, v in p["broll"].items() if v is not None}}
    title = (p.get("title") or "").strip()
    if title and p.get("title_card", True):
        opts["title"] = {"text": title, "duration": 3.0}
    base = ae.job_autoedit(_Scaled(ctx, 0.26, 0.8), {"media_id": media_id, "options": opts, "model": p.get("model"),
                                                 "external_sfx": True})
    report = base["report"]
    out_dir = media.output_dir("autoedit", ctx.job_id)
    edited = out_dir / Path(base["video"].split("?")[0]).name
    dur = float(report["output_duration"])

    # 3. efeitos, trilha e narracao
    events = plan_sfx(report, st, p.get("sfx") or {})
    mcfg = {**st.get("music", {}), **(p.get("music") or {})}
    music = None
    if mcfg.get("enabled", float(mcfg.get("volume", 0)) > 0) and float(mcfg.get("volume", 0.1)) > 0:
        music = pick_music(mcfg.get("mood", ""), mcfg.get("file"), hash(media_id) & 0xFFFF)
        if not music:
            notes.append(f"Sem trilha: coloque músicas livres de direitos em assets/music/{mcfg.get('mood', '')} "
                         "(ou direto em assets/music).")
    nar = None
    ncfg = p.get("narration") or {}
    if ncfg.get("enabled") and (ncfg.get("text") or "").strip():
        ctx.progress(0.81, "Gerando narração com voz de IA...")
        try:
            nar = voice.synthesize(ncfg["text"], out_dir / "narracao.mp3", ncfg.get("voice") or None,
                                   int(ncfg.get("rate") or 0), int(ncfg.get("pitch") or 0),
                                   owner=ncfg.get("owner") or "local")
        except voice.VoiceError as e:
            notes.append(str(e))
    final = edited
    if events or music or nar:
        final = out_dir / (edited.stem.replace("_editado", "") + "_youtube.mp4")
        mix_audio(edited, final, events, music, mcfg, nar, float(ncfg.get("at") or 0.3), dur,
                  ctx.sub(0.82, 0.9, "Mixando efeitos sonoros e trilha..."))
        edited.unlink(missing_ok=True)

    # 4. texto do post + thumbnails
    words_out = remap_words(words, [tuple(s) for s in report.get("segments", [])]) if words else []
    post = post_text(title, words_out, dur, style_id)
    thumbs: list[dict[str, Any]] = []
    tcfg = p.get("thumbnail") or {}
    if tcfg.get("enabled", True):
        texts = [t for t in (tcfg.get("texts") or []) if t.strip()] or thumbnail.suggest_texts(title, words_out)
        try:
            gen = thumbnail.generate(final, dur, out_dir, texts, tcfg.get("accent"), tcfg.get("font", "Anton"),
                                     ctx.sub(0.9, 0.99, "Criando thumbnails..."))
            thumbs = [{**g, "url": media.file_url(g.pop("path"))} for g in gen]
        except Exception as e:  # noqa: BLE001 - a thumb nao derruba o video
            notes.append(f"Thumbnail falhou: {e}")
    if opts.get("broll", {}).get("enabled") and not report.get("broll"):
        notes.append("B-roll pela fala: não encontrei temas na fala (dinheiro, oferta, prazo, cliente...) "
                     "ou o vídeo não tem fala.")
    report.update(style=style_id, style_detected=detected, voice=voice_id, sfx=len(events),
                  music=music.name if music else None, narration=bool(nar))
    (out_dir / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"media_id": media_id, "video": media.file_url(final), "thumb": base.get("thumb"),
            "srt": base.get("srt"), "report": report, "style": style_id, "style_label": st["label"],
            "sfx_events": events, "thumbnails": thumbs, "post": post, "notes": notes}


@register("thumbnail")
def job_thumbnail(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    """Thumbnails de um video da biblioteca (media_id) ou de um resultado (/files/...)."""
    from ...publish import local_file

    if p.get("video"):
        src = local_file(p["video"])
        dur = ffmpeg.probe(src)["duration"]
        words: list[dict[str, Any]] = []
    else:
        meta = media.get_meta(p["media_id"])
        src, dur = media.source_path(p["media_id"]), meta["duration"]
        tr = load_transcript(p["media_id"])
        words = all_words(tr) if tr else []
    out_dir = media.output_dir("thumbs", ctx.job_id)
    texts = [t for t in (p.get("texts") or []) if t.strip()] or thumbnail.suggest_texts(p.get("title") or "", words)
    gen = thumbnail.generate(src, dur, out_dir, texts, p.get("accent"), p.get("font") or "Anton", ctx.progress,
                             p.get("at"))
    return {"thumbnails": [{**g, "url": media.file_url(g.pop("path"))} for g in gen]}


@register("narration")
def job_narration(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    ctx.progress(0.1, "Gerando voz...")
    out_dir = media.output_dir("voz", ctx.job_id)
    out = voice.synthesize(p.get("text", ""), out_dir / "narracao.mp3", p.get("voice") or None,
                           int(p.get("rate") or 0), int(p.get("pitch") or 0), owner=p.get("owner") or "local")
    return {"audio": media.file_url(out)}
