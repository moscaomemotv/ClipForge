"""Projetos do Texto para Video (data/t2v/<id>/project.json) e os jobs da fila.

  t2v_plan   : roteiro/ideia (ou audio proprio) -> narracao por cena -> cenas -> imagens automaticas
  t2v_narrate: refaz so a fala das cenas cujo texto mudou no storyboard (cache por cena)
  t2v_render : video final + capa + texto do post
"""
from __future__ import annotations

import json
import re
import shutil
import time
import uuid
import zlib
from pathlib import Path
from typing import Any

from ... import config
from ...core import ffmpeg, local_ai, media, templates
from ...core.transcribe import all_words, transcribe
from ...worker import JobContext, register
from ..voice import profiles
from ..voice.engines import VoiceError
from . import ai_image, images, narration, planner, render, script_text, writer

ROOT = config.DATA_DIR / "t2v"
MAX_SCRIPT = 12000
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".webm"}


def project_dir(pid: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", pid or ""):
        raise ValueError("Projeto inválido")
    return ROOT / pid


def load(pid: str, owner: str | None = None) -> dict[str, Any]:
    f = project_dir(pid) / "project.json"
    if not f.is_file():
        raise FileNotFoundError("Projeto não encontrado")
    p = json.loads(f.read_text(encoding="utf-8"))
    if owner is not None and p.get("owner", "local") != owner:
        raise FileNotFoundError("Projeto não encontrado")
    return p


def save(p: dict[str, Any]) -> dict[str, Any]:
    d = project_dir(p["id"])
    d.mkdir(parents=True, exist_ok=True)
    p["updated_at"] = time.time()
    tmp = d / "project.json.tmp"
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(d / "project.json")
    return p


def list_projects(owner: str) -> list[dict[str, Any]]:
    out = []
    if ROOT.exists():
        for f in ROOT.glob("*/project.json"):
            try:
                p = json.loads(f.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            if p.get("owner", "local") == owner:
                first = next((s.get("image") for s in p.get("scenes", []) if s.get("image")), None)
                out.append({"id": p["id"], "title": p.get("title") or "Sem título", "format": p.get("format"),
                            "scenes": len(p.get("scenes", [])), "updated_at": p.get("updated_at", 0),
                            "thumb": media.file_url(f.parent / "images" / first["file"])
                            if first and first.get("kind") != "video" and (f.parent / "images" / first["file"]).is_file()
                            else None, "last_video": (p.get("last_render") or {}).get("video")})
    return sorted(out, key=lambda x: -x["updated_at"])[:40]


def public(p: dict[str, Any]) -> dict[str, Any]:
    """Projeto com URLs (/files/...) para a interface."""
    d = project_dir(p["id"])
    out = json.loads(json.dumps(p))
    for sc in out.get("scenes", []):
        img = sc.get("image")
        if img and img.get("file") and (d / "images" / img["file"]).is_file():
            img["url"] = media.file_url(d / "images" / img["file"])
        a = sc.get("audio")
        if a and a.get("file") and (d / "audio" / a["file"]).is_file():
            a["url"] = media.file_url(d / "audio" / a["file"])
        sc["stale"] = out.get("mode") != "upload" and bool(sc.get("text")) and (
            not a or a.get("key") != narration.scene_key(sc["text"], out["voice"]["ref"], out["voice"]["rate"],
                                                         out["voice"]["pitch"]))
    if out.get("audio", {}).get("file"):
        out["audio"]["url"] = media.file_url(d / out["audio"]["file"])
    return out


# ------------------------------------------------------------------ audio proprio

def save_audio_upload(fileobj, filename: str) -> dict[str, Any]:
    ext = Path(filename or "").suffix.lower()
    if ext not in AUDIO_EXTS:
        raise ValueError("Envie um áudio MP3, WAV, M4A, OGG, FLAC ou OPUS.")
    up = ROOT / "_uploads"
    up.mkdir(parents=True, exist_ok=True)
    aid = uuid.uuid4().hex[:12]
    out = up / f"{aid}{ext}"
    with out.open("wb") as f:
        while chunk := fileobj.read(1 << 20):
            f.write(chunk)
            if f.tell() > 300_000_000:
                f.close()
                out.unlink(missing_ok=True)
                raise ValueError("Áudio muito grande (máx. 300 MB).")
    try:
        info = ffmpeg.probe(out)
        if not info.get("has_audio"):
            raise ValueError
    except Exception as e:  # noqa: BLE001
        out.unlink(missing_ok=True)
        raise ValueError("Arquivo de áudio inválido.") from e
    return {"audio_id": f"{aid}{ext}", "seconds": round(float(info.get("duration") or 0), 2), "name": Path(filename).name}


# ------------------------------------------------------------------ criar / editar

def clean_script(text: str) -> str:
    """So o que deve ser falado (tira titulos, "Cena 1", marcacoes do ChatGPT...), com ponto no fim de cada linha."""
    return script_text.clean(text)


def new_project(p: dict[str, Any], owner: str) -> dict[str, Any]:
    fmt = p.get("format") if p.get("format") in render.FORMATS else "9:16"
    st = profiles.get_settings(owner)
    tpl = templates.get(p.get("template") or "") if p.get("template") else None
    voice = p.get("voice") or {}
    tone = p.get("tone") if p.get("tone") in writer.TONES else None
    im = p.get("images") or {}
    music = {k: v for k, v in (p.get("music") or {}).items() if v is not None}
    return {
        "id": uuid.uuid4().hex[:12], "owner": owner, "created_at": time.time(),
        "title": (p.get("title") or "").strip()[:120], "format": fmt,
        "mode": "upload" if p.get("audio_id") else "tts",
        "input": {"kind": p.get("input_kind") or "script", "text": (p.get("text") or "")[:MAX_SCRIPT]},
        "template": tpl["id"] if tpl else None, "theme": planner.theme_of(tpl), "tone": tone,
        "intensity": p.get("intensity") if p.get("intensity") in planner.INTENSITIES else "equilibrada",
        "voice": {"ref": voice.get("ref") or st["default_voice"] or "edge:pt-BR-FranciscaNeural",
                  "rate": max(-50, min(50, int(voice.get("rate") or 0))),
                  "pitch": max(-12.0, min(12.0, float(voice.get("pitch") or 0)))},
        "images": {"provider": im.get("provider") if im.get("provider") in images.PROVIDERS else "auto",
                   "style": im.get("style") if im.get("style") in writer.STYLES else writer.tone(tone)["style"]},
        "music": {"enabled": True, "volume": 0.2, "duck": 0.5, "mood": writer.tone(tone)["music"], **music},
        "sfx": {"enabled": True, "volume": 0.5, **(p.get("sfx") or {})},
        "caption": p.get("caption") or None,
        "audio": {}, "scenes": [],
    }


EDITABLE_SCENE = ("text", "keyword", "query", "type", "kenburns", "transition", "zoom", "enabled", "data", "prompt")
EDITABLE_PROJECT = ("title", "intensity", "music", "sfx", "caption")


def apply_edits(p: dict[str, Any], body: dict[str, Any]) -> dict[str, Any]:
    """Edicoes do storyboard: texto/efeito/imagem de cada cena, ordem, cenas novas e removidas."""
    for k in EDITABLE_PROJECT:
        if k in body:
            p[k] = body[k]
    if body.get("format") in render.FORMATS:
        p["format"] = body["format"]
    if "template" in body:
        tpl = templates.get(body["template"]) if body["template"] else None
        p["template"], p["theme"] = (tpl["id"] if tpl else None), planner.theme_of(tpl)
    if isinstance(body.get("voice"), dict):
        v = body["voice"]
        p["voice"] = {"ref": v.get("ref") or p["voice"]["ref"], "rate": max(-50, min(50, int(v.get("rate") or 0))),
                      "pitch": max(-12.0, min(12.0, float(v.get("pitch") or 0)))}
    if isinstance(body.get("scenes"), list):
        old = {s["id"]: s for s in p.get("scenes", [])}
        new: list[dict[str, Any]] = []
        for i, s in enumerate(body["scenes"][:200]):
            base = dict(old.get(s.get("id")) or {"id": f"n{uuid.uuid4().hex[:6]}", "type": "image", "data": {},
                                                  "sfx": [], "enabled": True, "kenburns": planner.KENBURNS[i % 4],
                                                  "transition": "auto", "zoom": "light"})
            for k in EDITABLE_SCENE:
                if k in s:
                    base[k] = s[k]
            if s.get("image") is None and "image" in s:
                base["image"] = None
            base["text"] = re.sub(r"\s+", " ", str(base.get("text") or "")).strip()[:600]
            if base.get("type") not in planner.TYPES:
                base["type"] = "image"
            new.append(base)
        p["scenes"] = new
    return p


# ------------------------------------------------------------------ etapas

def narrate(p: dict[str, Any], progress=lambda *_: None) -> list[str]:
    """Gera (ou reaproveita do cache) a fala de cada cena. Devolve avisos."""
    d = project_dir(p["id"])
    v = p["voice"]
    todo = [s for s in p["scenes"] if s.get("text")]
    for i, sc in enumerate(todo):
        progress(i / max(1, len(todo)), f"Narrando a cena {i + 1}/{len(todo)}...")
        sc["audio"] = narration.speak_scene(sc["text"], v["ref"], d / "audio", p.get("owner", "local"),
                                            v["rate"], v["pitch"])
    return []


def fill_images(p: dict[str, Any], progress=lambda *_: None, only_missing: bool = True) -> list[str]:
    """Figura de cada cena que ainda nao tem. Com IA: um prompt por cena (IA de texto) e todas as figuras de uma vez.
    O que a IA nao fizer vem dos bancos de foto; sem foto, cartao do tema. Devolve avisos."""
    d = project_dir(p["id"])
    notes: list[str] = []
    w, h = render.FORMATS[p["format"]]
    used = {s["image"].get("ref") for s in p["scenes"] if s.get("image") and s["image"].get("ref")}
    todo = [sc for sc in p["scenes"] if not (
        only_missing and sc.get("image") and (d / "images" / sc["image"].get("file", "")).is_file())]
    if not todo:
        return notes
    for i, sc in enumerate(todo):
        if not sc.get("query"):
            planner.finish_scene(sc, [{"w": t, "s": 0, "e": 0} for t in sc.get("text", "").split()], i)
    provider = p["images"]["provider"]
    local = ai_image.status()["kind"] == "local"
    can_draw = local and not local_ai.problem("image") and (provider == "ai" or local_ai.installed("image"))
    at = 0.0
    if provider in ("ai", "auto") and not local_ai.problem("text") and (provider == "ai" or local_ai.installed("text")):
        at = 0.35
        try:
            writer.art_direct(todo, p.get("title", ""), lambda v, m: progress(at * v, m))
        except local_ai.LocalAIError as e:
            notes.append(f"{e} Usei as palavras da própria fala para escolher as figuras.")
    if provider == "ai" and can_draw:
        try:
            draw_scenes(p, todo, lambda v, m: progress(at + (1 - at) * v, m))
            return notes
        except local_ai.LocalAIError as e:
            notes.append(f"{e} Usei fotos da internet no lugar.")
            can_draw = False
    elif provider == "ai" and local:
        notes.append(f"{local_ai.problem('image')} Usei fotos da internet no lugar.")
    if provider == "ai" and local:
        provider = "auto"
    left = []
    for i, sc in enumerate(todo):
        progress(at + (1 - at) * (0.5 if can_draw else 1) * i / len(todo), f"Buscando a figura da cena {i + 1}/{len(todo)}...")
        sc["image"] = images.auto_pick(sc, provider, p["theme"], d / "images", w, h, used,
                                       card=not (can_draw and provider == "auto"))
        if not sc["image"]:
            left.append(sc)
    if left:
        try:
            draw_scenes(p, left, lambda v, m: progress(at + (1 - at) * (0.5 + 0.5 * v), m))
        except local_ai.LocalAIError as e:
            notes.append(str(e))
            for sc in left:
                sc["image"] = images.auto_pick(sc, "icon", p["theme"], d / "images", w, h, used)
    return notes


def draw_scenes(p: dict[str, Any], scenes: list[dict[str, Any]], progress=lambda *_: None, again: bool = False) -> None:
    """Figuras pela IA local. again = desenha outra versao da mesma cena."""
    d = project_dir(p["id"]) / "images"
    jobs = []
    for sc in scenes:
        sc["seed"] = int(sc.get("seed") or 0) + 1 if again else int(sc.get("seed") or 0)
        prompt = writer.picture_prompt(sc, p["images"].get("style") or "cinema")
        seed = zlib.crc32(f"{p['id']}{sc['id']}".encode()) + sc["seed"]
        jobs.append((prompt, images.ai_file(sc, prompt, seed, d), seed))
    new = [j for j in jobs if not j[1].is_file()]
    local_ai.draw(new, render.FORMATS[p["format"]][1] > render.FORMATS[p["format"]][0], progress)
    for sc, (_, f, _) in zip(scenes, jobs):
        sc["image"] = {"file": f.name, "kind": "image", "source": "ai", "credit": "Figura criada por IA (SD-Turbo, Stability AI)"}


TIME_KEYS = ("t", "t_right", "count_at")


def index_times(sc: dict[str, Any], ws: list[dict[str, Any]]) -> None:
    """Tempos dentro da cena (itens da lista, lado direito, risco, sons...) viram indice da palavra: assim continuam
    certos depois da narracao real (o render converte de volta para segundos)."""
    def idx(t: Any) -> int:
        t = float(t or 0)
        return next((k for k, x in enumerate(ws) if x["s"] >= t - 0.01), max(0, len(ws) - 1))

    def walk(o: Any) -> None:
        if isinstance(o, dict):
            for key in TIME_KEYS:
                if isinstance(o.get(key), (int, float)):
                    o[f"{key}_i"] = idx(o[key])
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(sc.get("data") or {})
    walk(sc.get("sfx") or [])


def split_long(raw: list[dict[str, Any]], words: list[dict[str, Any]], max_s: float = 6.5) -> list[dict[str, Any]]:
    """Cena longa demais (ex.: a lista inteira numa cena so) vira varias cenas de 3 a 6 s: cada uma ganha a sua imagem.
    Numa lista, os itens seguem para a cena em que sao falados e continuam se acumulando na tela."""
    out: list[dict[str, Any]] = []
    for sc in raw:
        ws = [x for x in words if sc["start"] - 0.01 <= x["s"] < sc["end"] - 0.01]
        parts = planner.chunks(ws) if sc["end"] - sc["start"] > max_s and len(ws) > 6 else []
        if len(parts) < 2:
            out.append(sc)
            continue
        items = (sc.get("data") or {}).get("items") or []
        for k, (a, b) in enumerate(parts):
            start = sc["start"] if k == 0 else ws[a]["s"]
            end = sc["end"] if k == len(parts) - 1 else ws[b]["s"]
            sub = json.loads(json.dumps(sc))
            sub.update(id=f"{sc['id']}{'' if k == 0 else chr(97 + k)}", start=start, end=end, keyword="")
            if sc.get("type") == "list":
                starts = [sc["start"]] + [ws[x]["s"] for x, _ in parts[1:]]

                def part_of(t: float) -> int:
                    return max(i for i, st in enumerate(starts) if i == 0 or st <= t + 0.08)

                sub["data"]["items"] = [it for it in items if isinstance(it, dict) and part_of(float(it.get("t") or 0)) == k]
            elif k:
                sub.update(type="image", data={}, reason="cena longa dividida")
            sub["sfx"] = [e for e in sc.get("sfx") or [] if start - 0.01 <= float(e.get("t") or 0) < end]
            out.append(sub)
    return out


def snap_to_sentences(raw: list[dict[str, Any]], words: list[dict[str, Any]], reach: int = 3) -> list[dict[str, Any]]:
    """Troca de cena que cai a poucas palavras do fim de uma frase vai para o fim da frase (a figura nao muda no meio dela)."""
    ends = {i + 1 for i, x in enumerate(words) if x["w"][-1] in ".!?…"}
    gone: list[int] = []
    for a, b in zip(raw, raw[1:]):
        k = next((i for i, x in enumerate(words) if x["s"] >= b["start"] - 0.01), len(words))
        if k in ends or k >= len(words):
            continue
        near = sorted((e for e in ends if abs(e - k) <= reach and e < len(words)), key=lambda e: abs(e - k))
        for e in near:
            t = words[e]["s"]
            if a["start"] + 1.0 < t < b["end"] - 1.0:
                a["end"] = b["start"] = t
                break
            if e > k and abs(t - b["end"]) < 0.05 and t - a["start"] <= 7.5 and id(a) not in gone:
                a["end"] = b["end"]                  # a cena seguinte era so o resto da frase
                gone.append(id(b))
                break
    return [s for s in raw if id(s) not in gone]


def plan_scenes(p: dict[str, Any], words: list[dict[str, Any]], duration: float) -> None:
    w, h = render.FORMATS[p["format"]]
    tl = planner.plan(words, duration, p["intensity"], p["theme"], p.get("title", ""), {"w": w, "h": h})
    raw = sorted(tl["scenes"], key=lambda x: x["start"])
    for a, b in zip(raw, raw[1:]):   # sem buracos: nenhuma palavra fica fora de uma cena
        a["end"] = b["start"]
    if raw:
        raw[0]["start"] = 0.0
        raw[-1]["end"] = max(raw[-1]["end"], duration + 1.0)
    raw = snap_to_sentences(raw, words)
    raw = split_long(raw, words)
    scenes = []
    for n, sc in enumerate(raw):
        ws = [x for x in words if sc["start"] - 0.01 <= x["s"] < sc["end"] - 0.01]
        if not ws:
            continue
        sc = planner.finish_scene(dict(sc), words, n)
        sc["text"] = " ".join(x["w"] for x in ws)
        if sc.get("type") == "hook" and p.get("title"):
            sc["data"]["title"] = p["title"]
        index_times(sc, ws)
        if p["mode"] == "upload":
            sc["words"] = [{"w": x["w"], "s": round(x["s"] - sc["start"], 3), "e": round(x["e"] - sc["start"], 3)}
                           for x in ws]
        scenes.append(sc)
    p["scenes"] = scenes
    p["planner"] = "diretor" if planner._director() else "regras"


@register("t2v_plan")
def job_plan(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    owner = params.get("owner") or "local"
    p = new_project(params, owner)
    d = project_dir(p["id"])
    d.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    try:
        if p["mode"] == "upload":
            src = (ROOT / "_uploads" / str(params["audio_id"])).resolve()
            if (ROOT / "_uploads").resolve() not in src.parents or not src.is_file():
                raise ValueError("Áudio enviado não encontrado; envie de novo.")
            dst = d / f"narracao{src.suffix}"
            shutil.move(str(src), dst)
            info = ffmpeg.probe(dst)
            p["audio"] = {"file": dst.name, "seconds": round(float(info.get("duration") or 0), 2)}
            ctx.progress(0.02, "Transcrevendo o seu áudio (faster-whisper)...")
            tr = transcribe(dst, params.get("model"), on_progress=lambda v: ctx.progress(0.02 + 0.5 * v))
            words = all_words(tr)
            if not words:
                raise ValueError("Não encontrei fala no áudio enviado.")
            p["input"]["text"] = " ".join(w["w"] for w in words)
            plan_scenes(p, words, p["audio"]["seconds"])
        else:
            text = p["input"]["text"]
            if p["input"]["kind"] == "idea":
                ctx.progress(0.02, "Transformando a ideia em roteiro...")
                title, text, origin = planner.expand_idea(text, p["tone"] or "dark", int(params.get("seconds") or 60),
                                                          ctx.sub(0.02, 0.3))
                p["title"] = p["title"] or title
                p["input"]["script"] = text
                if origin == "modelo":
                    notes.append(f"{local_ai.problem('text')} O roteiro veio de um modelo pronto: ajuste o texto das cenas.")
                else:
                    notes.append(CHECK_FACTS)
            script = clean_script(text)
            p["title"] = p["title"] or script_text.parse(text)[1]
            if len(script.split()) < 3:
                raise ValueError("Escreva o roteiro (ou a ideia) do vídeo.")
            est = narration.estimate_words(script, p["voice"]["rate"])
            plan_scenes(p, est, est[-1]["e"])
            ctx.progress(0.3, "Gerando a narração...")
            narrate(p, ctx.sub(0.3, 0.5))
        ctx.progress(0.5, "Escolhendo as figuras das cenas...")
        notes += fill_images(p, ctx.sub(0.5, 0.98))
    except VoiceError as e:
        raise RuntimeError(str(e)) from e
    p["notes"] = notes
    save(p)
    ctx.progress(1.0, "Storyboard pronto")
    return {"project": public(p), "notes": notes}


CHECK_FACTS = "Roteiro escrito por IA: confira nomes, datas e números antes de publicar."


class _Stage:
    """Contexto de um job que ocupa so uma faixa da barra de progresso."""

    def __init__(self, ctx: JobContext, a: float, b: float):
        self.job_id, self._ctx, self._a, self._b = ctx.job_id, ctx, a, b

    def progress(self, value: float, message: str | None = None) -> None:
        self._ctx.progress(self._a + (self._b - self._a) * max(0.0, min(1.0, value)), message)

    def sub(self, start: float, end: float, prefix: str | None = None):
        return lambda v, m=None: self.progress(start + (end - start) * v, m if m is not None else prefix)


@register("t2v_auto")
def job_auto(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    """Um clique: roteiro -> narracao -> figuras -> video pronto (o storyboard fica salvo para ajustes)."""
    out = job_plan(_Stage(ctx, 0.0, 0.65), params)                                    # type: ignore[arg-type]
    pid = out["project"]["id"]
    res = job_render(_Stage(ctx, 0.65, 1.0), {"project_id": pid, "owner": params.get("owner")})   # type: ignore[arg-type]
    return {**res, "project": public(load(pid)), "notes": out["notes"] + res["notes"]}


@register("t2v_script")
def job_script(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    """Escreve o roteiro a partir da ideia, para a pessoa ler e ajustar antes de virar video."""
    title, text, origin = planner.expand_idea(params["text"], params.get("tone") or "dark", int(params.get("seconds") or 60),
                                              ctx.sub(0.0, 1.0))
    ctx.progress(1.0, "Roteiro pronto")
    return {"title": title, "text": text, "ai": origin == "ia",
            "note": CHECK_FACTS if origin == "ia" else f"{local_ai.problem('text')} Este é um modelo pronto para você editar."}


@register("t2v_draw")
def job_draw(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    """Outra figura por IA para uma cena."""
    p = load(params["project_id"], params.get("owner"))
    sc = next((s for s in p["scenes"] if s["id"] == params["scene_id"]), None)
    if not sc:
        raise ValueError("Cena não encontrada")
    if params.get("prompt"):
        sc["prompt"] = str(params["prompt"])[:400]
    draw_scenes(p, [sc], ctx.sub(0.0, 1.0), again=True)
    fresh = load(p["id"])                       # o storyboard pode ter mudado enquanto desenhava
    for s in fresh["scenes"]:
        if s["id"] == sc["id"]:
            s.update(image=sc["image"], seed=sc["seed"], prompt=sc.get("prompt"))
    save(fresh)
    ctx.progress(1.0, "Figura pronta")
    return {"project": public(fresh)}


@register("t2v_narrate")
def job_narrate(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    p = load(params["project_id"], params.get("owner"))
    if p["mode"] == "upload":
        return {"project": public(p)}
    try:
        narrate(p, ctx.sub(0.0, 0.8))
    except VoiceError as e:
        raise RuntimeError(str(e)) from e
    fill_images(p, ctx.sub(0.8, 0.99))
    save(p)
    ctx.progress(1.0, "Narração atualizada")
    return {"project": public(p)}


@register("t2v_render")
def job_render(ctx: JobContext, params: dict[str, Any]) -> dict[str, Any]:
    p = load(params["project_id"], params.get("owner"))
    try:
        if p["mode"] != "upload":
            narrate(p, ctx.sub(0.0, 0.12, "Conferindo a narração..."))
    except VoiceError as e:
        raise RuntimeError(str(e)) from e
    fill_images(p, ctx.sub(0.12, 0.15))
    save(p)
    out_dir = media.output_dir("t2v", ctx.job_id)
    res = render.render(p, project_dir(p["id"]), out_dir, ctx.sub(0.15, 1.0))
    result = {
        "project_id": p["id"], "video": media.file_url(res["video"]), "duration": res["duration"],
        "format": res["format"], "thumbnails": [{**{k: v for k, v in t.items() if k != "path"}, "url": media.file_url(t["path"])}
                       for t in res["thumbnails"]],
        "post": res["post"], "sfx": res["sfx"], "music": res["music"], "notes": res["notes"],
        "timeline": media.file_url(res["timeline"]),
    }
    p["last_render"] = {"video": result["video"], "job_id": ctx.job_id, "at": time.time()}
    save(p)
    return result
