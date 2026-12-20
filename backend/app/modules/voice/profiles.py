"""Vozes clonadas e preferencias de voz de cada usuario. Tudo fica so neste PC (data/voices).

Cada voz clonada tem: a amostra tratada (sample.wav), o registro de consentimento (meta.json)
e um cache das caracteristicas da voz (conds.pt, criado pelo motor no 1o uso).
Alem disso, toda confirmacao e toda exclusao entram num livro de registro que so cresce
(data/voices/consentimentos.jsonl): apagar a voz apaga a amostra, mas nao o historico.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ... import config
from ...core import ffmpeg
from .engines import DEFAULT_VOICE, VoiceError, split_ref

VOICES_DIR = config.DATA_DIR / "voices"
CONSENT_LOG = VOICES_DIR / "consentimentos.jsonl"
TERMS_VERSION = "2026-12-20"
MIN_SAMPLE, MAX_SAMPLE = 6.0, 40.0

CONSENT_TEXT = {
    "own": ("Declaro que a voz desta amostra é a MINHA voz, gravada por mim, e que quero usá-la para gerar "
            "narrações sintéticas no ClipForge."),
    "authorized": ("Declaro que tenho autorização expressa da pessoa dona desta voz para cloná-la e usá-la em "
                   "narrações sintéticas no ClipForge, e que ela sabe como a voz será usada."),
}
CONSENT_RULES = ("Não use a voz clonada para se passar por outra pessoa, enganar, fraudar ou difamar. "
                 "Os áudios gerados levam uma marca de \"voz sintética\" nos metadados e uma marca-d'água inaudível.")


def _owner_dir(owner: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", owner or "local")[:80]
    d = VOICES_DIR / safe
    d.mkdir(parents=True, exist_ok=True)
    return d


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _log(entry: dict[str, Any]) -> None:
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    with open(CONSENT_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ preferencias

def get_settings(owner: str) -> dict[str, Any]:
    f = _owner_dir(owner) / "settings.json"
    base = {"default_voice": DEFAULT_VOICE, "rate": 0, "pitch": 0.0, "exaggeration": 0.5}
    if f.is_file():
        try:
            base.update(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    # voz padrao apagada? volta para a padrao do app
    eng, vid = split_ref(base["default_voice"])
    if eng == "clone" and not (_owner_dir(owner) / vid / "meta.json").is_file():
        base["default_voice"] = DEFAULT_VOICE
    return base


def save_settings(owner: str, data: dict[str, Any]) -> dict[str, Any]:
    cur = get_settings(owner)
    for k in ("default_voice", "rate", "pitch", "exaggeration"):
        if k in data and data[k] is not None:
            cur[k] = data[k]
    eng, vid = split_ref(cur["default_voice"])
    if eng == "clone":
        get_profile(owner, vid)  # valida que a voz e desse usuario
    (_owner_dir(owner) / "settings.json").write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
    return cur


# ------------------------------------------------------------------ vozes clonadas

def _public(meta: dict[str, Any]) -> dict[str, Any]:
    c = meta.get("consent", {})
    return {"id": meta["id"], "ref": f"clone:{meta['id']}", "name": meta["name"], "created_at": meta["created_at"],
            "seconds": meta.get("seconds"), "consent": {"kind": c.get("kind"), "speaker_name": c.get("speaker_name"),
                                                        "confirmed_at": c.get("confirmed_at"), "id": c.get("id")}}


def list_profiles(owner: str) -> list[dict[str, Any]]:
    out = []
    for f in sorted(_owner_dir(owner).glob("*/meta.json")):
        try:
            out.append(_public(json.loads(f.read_text(encoding="utf-8"))))
        except (ValueError, KeyError):
            continue
    return sorted(out, key=lambda m: m["created_at"], reverse=True)


def get_profile(owner: str, voice_id: str) -> dict[str, Any]:
    if not re.fullmatch(r"[a-f0-9]{12}", voice_id or ""):
        raise VoiceError("Voz clonada não encontrada")
    d = _owner_dir(owner) / voice_id
    f = d / "meta.json"
    if not f.is_file():
        raise VoiceError("Voz clonada não encontrada (ela é de outro usuário ou foi apagada)")
    meta = json.loads(f.read_text(encoding="utf-8"))
    meta["dir"] = d
    return meta


def sample_path(owner: str, voice_id: str) -> Path:
    return get_profile(owner, voice_id)["dir"] / "sample.wav"


def prepare_sample(src: Path, dst: Path) -> float:
    """Limpa a amostra: so a voz, mono 24 kHz, sem silencio no comeco/fim, ruido de fundo reduzido."""
    # 2 passos: no FFmpeg 6 a cadeia silenceremove + loudnorm num filtro so pode travar
    clean = ("highpass=f=70,lowpass=f=11000,afftdn=nf=-25,"
             "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2:"
             "stop_periods=-1:stop_duration=0.8:stop_threshold=-45dB")
    mid = dst.with_suffix(".limpa.wav")
    try:
        ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", src, "-vn", "-af", clean, "-ac", "1",
                                     "-ar", "24000", "-c:a", "pcm_s16le", mid))
        ffmpeg.run(ffmpeg.ffmpeg_cmd("-y", "-hide_banner", "-nostdin", "-i", mid, "-af", "loudnorm=I=-20:TP=-2:LRA=11",
                                     "-ar", "24000", "-t", str(MAX_SAMPLE), "-c:a", "pcm_s16le", dst))
    except Exception as e:  # noqa: BLE001
        raise VoiceError("Não consegui ler esse arquivo de áudio. Envie WAV, MP3, M4A, OGG/WEBM ou um vídeo com a sua fala.") from e
    finally:
        mid.unlink(missing_ok=True)
    dur = float(ffmpeg.probe(dst).get("duration") or 0)
    if dur < MIN_SAMPLE:
        dst.unlink(missing_ok=True)
        raise VoiceError(f"A amostra ficou com {dur:.1f} s de fala. Grave pelo menos {MIN_SAMPLE:.0f} s "
                         "(o ideal é 10 a 20 s), num lugar silencioso.")
    return dur


def create_profile(owner: str, src: Path, name: str, kind: str, speaker_name: str, accepted: bool,
                   who: dict[str, Any]) -> dict[str, Any]:
    name = (name or "").strip()[:60] or "Minha voz"
    speaker_name = (speaker_name or "").strip()[:80]
    if not accepted:
        raise VoiceError("Para clonar, confirme a declaração de que a voz é sua ou de que você tem autorização.")
    if kind not in CONSENT_TEXT:
        raise VoiceError("Escolha se a voz é sua ou de outra pessoa que autorizou.")
    if not speaker_name:
        raise VoiceError("Informe o nome da pessoa dona da voz.")
    vid = uuid.uuid4().hex[:12]
    d = _owner_dir(owner) / vid
    d.mkdir(parents=True)
    try:
        dur = prepare_sample(src, d / "sample.wav")
    except Exception:
        shutil.rmtree(d, ignore_errors=True)
        raise
    sha = hashlib.sha256((d / "sample.wav").read_bytes()).hexdigest()
    consent = {"id": uuid.uuid4().hex, "event": "consent", "voice_id": vid, "voice_name": name, "owner": owner,
               "account_email": who.get("email"), "kind": kind, "speaker_name": speaker_name,
               "declaration": CONSENT_TEXT[kind], "rules": CONSENT_RULES, "terms_version": TERMS_VERSION,
               "confirmed_at": _now(), "ip": who.get("ip"), "user_agent": (who.get("user_agent") or "")[:200],
               "sample_sha256": sha, "sample_seconds": round(dur, 2)}
    meta = {"id": vid, "name": name, "created_at": time.time(), "seconds": round(dur, 1), "consent": consent}
    (d / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    _log(consent)
    return _public(meta)


def delete_profile(owner: str, voice_id: str, who: dict[str, Any]) -> None:
    meta = get_profile(owner, voice_id)
    shutil.rmtree(meta["dir"], ignore_errors=True)
    _log({"event": "deleted", "voice_id": voice_id, "owner": owner, "consent_id": meta["consent"].get("id"),
          "at": _now(), "ip": who.get("ip")})


def consent_record(owner: str, voice_id: str) -> dict[str, Any]:
    return get_profile(owner, voice_id)["consent"]
