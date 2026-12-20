"""Texto em voz do ClipForge: um ponto unico para gerar fala com qualquer motor.

- texto livre ou roteiro ([pausa 2], [voz: ...], "Nome: fala" com uma voz por personagem)
- velocidade e tom iguais para todos os motores
- volume padronizado e metadados de "voz sintetica" em todo arquivo gerado
- aplicar no video: substituir o audio ou narrar por cima (o som original abaixa sozinho)
"""
from __future__ import annotations

import re
import shutil
import threading
import wave
from pathlib import Path
from typing import Any, Callable

from ...core import ffmpeg, media
from ...worker import JobContext, register
from . import clone_runner, engines, profiles
from .engines import VoiceError, split_ref

Progress = Callable[[float, str | None], None]
SR = 24000
MAX_TEXT = 20000
PREVIEW_TEXT = "Olá! Esta é uma prévia da voz que vai narrar os seus vídeos no ClipForge."
_piper_lock = threading.Lock()

SYNTH_COMMENT = "Voz sintética gerada por IA (ClipForge)"


def _noop(_v: float, _m: str | None = None) -> None:
    pass


# ------------------------------------------------------------------ texto -> trechos

def chunk_text(text: str, max_len: int = 220) -> list[str]:
    """Quebra em frases (o motor de clonagem fala no maximo ~40 s por vez)."""
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?…;:])\s+", text)
    out: list[str] = []
    for s in sentences:
        while len(s) > max_len:  # frase enorme: corta na virgula ou no espaco
            cut = max(s.rfind(",", 0, max_len), s.rfind(" ", 0, max_len))
            cut = cut if cut > max_len // 3 else max_len
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if out and len(out[-1]) + len(s) + 1 <= max_len // 2:
            out[-1] += " " + s  # junta frases muito curtas
        elif s:
            out.append(s)
    return out


_TAG = re.compile(r"\[(pausa|pause|voz|voice)\s*:?\s*([^\]]*)\]", re.I)


def parse_script(text: str, default_voice: str, speakers: dict[str, str] | None = None,
                 script: bool = True) -> list[dict[str, Any]]:
    """Vira uma lista de {"say": texto, "voice": ref} e {"pause": segundos}."""
    segs: list[dict[str, Any]] = []
    if not script:
        return [{"say": text.strip(), "voice": default_voice}] if text.strip() else []
    spk = {k.strip().lower(): v for k, v in (speakers or {}).items() if k.strip() and v}
    voice = default_voice
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            if segs and "pause" not in segs[-1]:
                segs.append({"pause": 0.5})
            continue
        line_voice = voice
        m = re.match(r"^([\wÀ-ÿ][\wÀ-ÿ .'-]{0,30}):\s+(.*)$", line)
        if m and m.group(1).strip().lower() in spk:
            line_voice, line = spk[m.group(1).strip().lower()], m.group(2)
        pos = 0
        for t in _TAG.finditer(line):
            before = line[pos:t.start()].strip()
            if before:
                segs.append({"say": before, "voice": line_voice})
            kind, arg = t.group(1).lower(), t.group(2).strip()
            if kind in ("pausa", "pause"):
                num = re.search(r"\d+(?:[.,]\d+)?", arg)
                segs.append({"pause": min(10.0, float(num.group().replace(",", "."))) if num else 0.8})
            else:
                ref = spk.get(arg.lower(), arg)
                if ref:
                    line_voice = voice = ref
            pos = t.end()
        rest = line[pos:].strip()
        if rest:
            segs.append({"say": rest, "voice": line_voice})
    # junta falas seguidas da mesma voz
    merged: list[dict[str, Any]] = []
    for s in segs:
        if merged and "say" in s and "say" in merged[-1] and merged[-1]["voice"] == s["voice"]:
            merged[-1]["say"] += " " + s["say"]
        else:
            merged.append(s)
    return merged


# ------------------------------------------------------------------ geracao

def _post_filter(engine: str, rate: int, pitch: float) -> str:
    """Velocidade/tom feitos no FFmpeg para os motores que nao tem esse controle nativo."""
    f: list[str] = []
    if engine != "edge" and abs(pitch) >= 0.1:
        k = 2 ** (pitch / 12.0)
        f += [f"asetrate={SR * k:.1f}", f"aresample={SR}", f"atempo={1 / k:.5f}"]
    if engine == "clone" and rate:
        f.append(f"atempo={max(0.5, min(2.0, 1 + rate / 100.0)):.4f}")
    return ",".join(f) or "anull"


def speak(text: str, voice: str, out_wav: Path, owner: str, rate: int = 0, pitch: float = 0.0,
          exaggeration: float = 0.5, progress: Progress = _noop) -> dict[str, Any]:
    """Um trecho com uma voz -> WAV 24 kHz mono ja com velocidade/tom aplicados."""
    engine, vid = split_ref(voice)
    raw = out_wav.with_suffix(".raw.wav")
    info: dict[str, Any] = {"engine": engine, "voice": f"{engine}:{vid}"}
    if engine == "piper":
        with _piper_lock:
            engines.synth_piper(text, vid, raw, rate, progress)
    elif engine == "edge":
        engines.synth_edge(text, vid, raw, rate, pitch)
    elif engine == "clone":
        prof = profiles.get_profile(owner, vid)
        info["consent_id"] = prof["consent"].get("id")
        clone_runner.synth(prof["dir"] / "sample.wav", prof["dir"] / "conds.pt", chunk_text(text), raw,
                           exaggeration=max(0.25, min(1.5, exaggeration)), on_progress=progress)
    else:
        raise VoiceError(f"Motor de voz desconhecido: {engine}")
    ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", raw, "-af", _post_filter(engine, rate, pitch), "-ac", "1", "-ar", str(SR),
                                 "-c:a", "pcm_s16le", out_wav))
    raw.unlink(missing_ok=True)
    return info


def tag_args(info: dict[str, Any], fmt: str) -> list[str]:
    """Marcacao discreta de voz sintetica nos metadados (MP3: ID3, WAV: INFO, MP4: udta)."""
    comment = SYNTH_COMMENT
    if info.get("consent_ids"):
        comment += f"; voz clonada com consentimento registrado ({', '.join(info['consent_ids'])})"
    a = ["-metadata", f"comment={comment}", "-metadata", "synthetic_voice=true", "-metadata", "ai_generated=true",
         "-metadata", f"encoded_by=ClipForge Voz ({'+'.join(sorted(info.get('engines', [])))})"]
    if fmt == "mp3":
        a += ["-id3v2_version", "3", "-write_id3v1", "1"]
    if fmt == "mp4":
        a += ["-movflags", "+use_metadata_tags+faststart"]
    return a


def synthesize(text: str, out: Path, voice: str, owner: str = "local", rate: int = 0, pitch: float = 0.0,
               exaggeration: float = 0.5, script: bool = False, speakers: dict[str, str] | None = None,
               progress: Progress = _noop) -> dict[str, Any]:
    """Gera o arquivo final (out .mp3 ou .wav). Devolve {path, seconds, engines, consent_ids}."""
    text = (text or "").strip()
    if not text:
        raise VoiceError("Escreva o texto que vai ser falado.")
    if len(text) > MAX_TEXT:
        raise VoiceError(f"Texto muito longo (máx. {MAX_TEXT} caracteres). Divida em partes.")
    rate, pitch = max(-50, min(50, int(rate))), max(-12.0, min(12.0, float(pitch)))
    segs = parse_script(text, voice, speakers, script)
    if not any("say" in s for s in segs):
        raise VoiceError("O roteiro não tem nenhuma fala.")
    tmp = out.parent / (out.stem + "_partes")
    tmp.mkdir(parents=True, exist_ok=True)
    try:
        return _render(segs, tmp, out, owner, rate, pitch, exaggeration, progress)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _render(segs: list[dict[str, Any]], tmp: Path, out: Path, owner: str, rate: int, pitch: float,
            exaggeration: float, progress: Progress) -> dict[str, Any]:
    pcm = bytearray()
    info: dict[str, Any] = {"engines": set(), "consent_ids": []}
    says = [s for s in segs if "say" in s]
    total_chars = sum(len(s["say"]) for s in says) or 1
    done_chars = 0
    for i, s in enumerate(segs):
        if "pause" in s:
            pcm += b"\x00\x00" * int(SR * s["pause"])
            continue
        share = len(s["say"]) / total_chars
        sub = (lambda base, w: (lambda v, m=None: progress(0.02 + 0.88 * (base + w * v), m)))(done_chars / total_chars, share)
        sub(0.0, f"Gerando fala {says.index(s) + 1}/{len(says)}...")
        piece = tmp / f"{i:03d}.wav"
        r = speak(s["say"], s["voice"], piece, owner, rate, pitch, exaggeration, sub)
        info["engines"].add(r["engine"])
        if r.get("consent_id") and r["consent_id"] not in info["consent_ids"]:
            info["consent_ids"].append(r["consent_id"])
        with wave.open(str(piece), "rb") as w:
            pcm += w.readframes(w.getnframes())
        done_chars += len(s["say"])
    joined = tmp / "junto.wav"
    with wave.open(str(joined), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(pcm))
    progress(0.92, "Padronizando volume e gravando o arquivo...")
    fmt = "wav" if out.suffix.lower() == ".wav" else "mp3"
    codec = ["-c:a", "pcm_s16le"] if fmt == "wav" else ["-c:a", "libmp3lame", "-b:a", "192k"]
    ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", joined, "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-ar", "44100", "-ac", "1",
                                 *codec, *tag_args(info, fmt), out))
    seconds = len(pcm) / 2 / SR
    return {"path": out, "seconds": round(seconds, 2), "engines": sorted(info["engines"]),
            "consent_ids": info["consent_ids"]}


def apply_to_video(video: Path, audio: Path, out: Path, mode: str = "mix", at: float = 0.0, original_volume: float = 0.35,
                   info: dict[str, Any] | None = None, progress: Progress = _noop) -> Path:
    """mode=replace troca o audio; mode=mix narra por cima e abaixa o som original enquanto a voz fala."""
    meta = ffmpeg.probe(video)
    vdur = float(meta.get("duration") or 0)
    adur = float(ffmpeg.probe(audio).get("duration") or 0)
    end = at + adur
    d = int(max(0.0, at) * 1000)
    has_audio = bool(meta.get("has_audio", True))
    if mode == "replace" or not has_audio:
        fc = f"[1:a]aresample=48000,adelay={d}|{d},apad[a]"
    else:
        ov = max(0.0, min(1.0, original_volume))
        fc = (f"[1:a]aresample=48000,adelay={d}|{d},apad,asplit=2[nar][sc];"
              f"[0:a]aresample=48000,apad[orig];"
              f"[orig][sc]sidechaincompress=threshold=0.015:ratio={2 + 18 * (1 - ov):.1f}:attack=20:release=400[duck];"
              f"[duck][nar]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89:level=false[a]")
    longer = end > vdur + 0.05
    total = max(vdur, end)
    if longer:  # narracao passa do fim: congela o ultimo quadro ate a voz terminar
        vf = ["-filter_complex", fc + f";[0:v]tpad=stop_mode=clone:stop_duration={end - vdur + 0.3:.2f}[v]",
              "-map", "[v]", "-map", "[a]", *ffmpeg.encode_args()]
    else:
        vf = ["-filter_complex", fc, "-map", "0:v:0", "-map", "[a]", "-c:v", "copy"]
    cmd = ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", video, "-i", audio, *vf, "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}",
                            *tag_args(info or {}, "mp4"), out)
    ffmpeg.run_with_progress(cmd, total, progress)
    return out


# ------------------------------------------------------------------ jobs

@register("voice_tts")
def job_voice_tts(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    owner = p.get("owner") or "local"
    st = profiles.get_settings(owner)
    voice = p.get("voice") or st["default_voice"]
    fmt = "wav" if p.get("format") == "wav" else "mp3"
    out_dir = media.output_dir("voz", ctx.job_id)
    name = ffmpeg.safe_name(p.get("name") or "narracao")[:40] or "narracao"
    apply = p.get("apply") or {}
    has_video = bool(p.get("media_id"))
    gen = ctx.sub(0.0, 0.7 if has_video else 1.0)
    res = synthesize(p.get("text", ""), out_dir / f"{name}.{fmt}", voice, owner,
                     int(p.get("rate", st["rate"]) or 0), float(p.get("pitch", st["pitch"]) or 0),
                     float(p.get("exaggeration", st["exaggeration"]) or 0.5), bool(p.get("script")),
                     p.get("speakers") or {}, gen)
    result: dict[str, Any] = {"audio": media.file_url(res["path"]), "seconds": res["seconds"],
                              "engines": res["engines"], "voice": voice, "cloned": bool(res["consent_ids"])}
    if has_video:
        src = media.source_path(p["media_id"])
        vid_out = out_dir / f"{Path(media.get_meta(p['media_id'])['name']).stem[:40]}_voz.mp4"
        apply_to_video(src, res["path"], vid_out, apply.get("mode", "mix"), float(apply.get("at") or 0),
                       float(apply.get("original_volume", 0.35)),
                       {"engines": res["engines"], "consent_ids": res["consent_ids"]},
                       ctx.sub(0.7, 0.99, "Aplicando a voz no vídeo..."))
        result["video"] = media.file_url(vid_out)
    ctx.progress(1.0, "Pronto")
    return result


@register("voice_preview")
def job_voice_preview(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    out = media.output_dir("voz", ctx.job_id) / "previa.mp3"
    res = synthesize(p.get("text") or PREVIEW_TEXT, out, p["voice"], p.get("owner") or "local", int(p.get("rate") or 0),
                     float(p.get("pitch") or 0), float(p.get("exaggeration") or 0.5), progress=ctx.progress)
    return {"audio": media.file_url(out), "seconds": res["seconds"], "voice": p["voice"]}


@register("voice_clone_install")
def job_clone_install(ctx: JobContext, _p: dict[str, Any]) -> dict[str, Any]:
    st = clone_runner.install(ctx.progress)
    ctx.progress(1.0, "Motor de clonagem pronto")
    return {"status": st}
