"""Testes da area Voz: roteiro, consentimento, metadados de voz sintetica, aplicar no video
e o protocolo do motor de clonagem (com um motor falso, sem baixar o modelo)."""
from __future__ import annotations

import json
import math
import os
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_voice_"))
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))
os.environ.setdefault("CLIPFORGE_LOGIN", "off")

from app import config  # noqa: E402
from app.core import ffmpeg  # noqa: E402
from app.modules.voice import clone_runner, engines, profiles, studio  # noqa: E402
from app.modules.voice.engines import VoiceError  # noqa: E402


def tone_wav(path: Path, seconds: float, freq: float = 180.0, sr: int = 24000) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        frames = bytearray()
        for i in range(int(seconds * sr)):
            t = i / sr
            v = 0.3 * math.sin(2 * math.pi * freq * t) * (1 + 0.4 * math.sin(2 * math.pi * 3 * t))
            frames += struct.pack("<h", int(v * 32767))
        w.writeframes(bytes(frames))
    return path


def fake_piper(text, name, out_wav, rate=0, progress=None):
    return tone_wav(out_wav, max(0.4, len(text) * 0.03))


def tags(path: Path) -> dict[str, str]:
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", str(path)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    return {k.lower(): v for k, v in json.loads(out)["format"].get("tags", {}).items()}


def test_chunk_and_script():
    chunks = studio.chunk_text("Oi. " + "palavra " * 120 + "fim. Tchau!")
    assert all(len(c) <= 220 for c in chunks) and chunks[-1].endswith("Tchau!")
    segs = studio.parse_script("Narrador: Olá pessoal! [pausa 1,5] Tudo bem?\n\nAna: Oi! [voz: edge:pt-BR-FranciscaNeural] Fim",
                               "piper:pt_BR-faber-medium", {"Ana": "piper:pt_BR-cadu-medium"})
    assert segs[0] == {"say": "Narrador: Olá pessoal!", "voice": "piper:pt_BR-faber-medium"}  # nome sem voz fica no texto
    assert segs[1] == {"pause": 1.5}
    assert {"pause": 0.5} in segs
    assert {"say": "Oi!", "voice": "piper:pt_BR-cadu-medium"} in segs
    assert segs[-1] == {"say": "Fim", "voice": "edge:pt-BR-FranciscaNeural"}
    # texto livre nao interpreta marcacoes
    assert studio.parse_script("A: [pausa]", "x", script=False) == [{"say": "A: [pausa]", "voice": "x"}]
    assert engines.split_ref("pt-BR-AntonioNeural") == ("edge", "pt-BR-AntonioNeural")
    assert engines.split_ref("") == ("piper", "pt_BR-faber-medium")


def test_synthesize_marks_synthetic(monkeypatch):
    monkeypatch.setattr(engines, "synth_piper", fake_piper)
    out = TMP / "fala.mp3"
    res = studio.synthesize("Olá [pausa 1] mundo, tudo certo?", out, "piper:pt_BR-faber-medium", rate=10, pitch=2,
                            script=True)
    assert out.is_file() and res["seconds"] > 1.0 and res["engines"] == ["piper"]
    t = tags(out)
    assert "sintética" in t.get("comment", "") and t.get("synthetic_voice") == "true"
    wav = studio.synthesize("Teste em wav.", TMP / "fala.wav", "piper:pt_BR-jeff-medium")
    assert "ICMT" in wav["path"].read_bytes()[:4000].decode("latin-1")


def test_consent_and_profile_flow():
    src = tone_wav(TMP / "minha_voz.wav", 12)
    who = {"email": None, "ip": "127.0.0.1", "user_agent": "pytest"}
    with pytest.raises(VoiceError):
        profiles.create_profile("local", src, "Eu", "own", "Marcelo", False, who)   # sem confirmar
    with pytest.raises(VoiceError):
        profiles.create_profile("local", src, "Eu", "own", "", True, who)           # sem nome
    with pytest.raises(VoiceError):
        profiles.create_profile("local", tone_wav(TMP / "curta.wav", 2), "Eu", "own", "Marcelo", True, who)
    p = profiles.create_profile("local", src, "Minha voz", "own", "Marcelo", True, who)
    assert p["ref"].startswith("clone:") and p["consent"]["kind"] == "own" and p["seconds"] >= 6
    rec = profiles.consent_record("local", p["id"])
    assert rec["declaration"] == profiles.CONSENT_TEXT["own"] and len(rec["sample_sha256"]) == 64
    # outro usuario nao enxerga
    assert profiles.list_profiles("outro") == []
    with pytest.raises(VoiceError):
        profiles.get_profile("outro", p["id"])
    profiles.save_settings("local", {"default_voice": p["ref"], "rate": 5})
    assert profiles.get_settings("local")["default_voice"] == p["ref"]
    profiles.delete_profile("local", p["id"], who)
    assert profiles.get_settings("local")["default_voice"] == engines.DEFAULT_VOICE
    log = [json.loads(x) for x in profiles.CONSENT_LOG.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in log if e.get("voice_id") == p["id"]] == ["consent", "deleted"]


FAKE_WORKER = r'''
import json, sys, wave, struct, math
out = sys.stdout
out.write("@@" + json.dumps({"ok": True}) + "\n"); out.flush()
for line in sys.stdin:
    cmd = json.loads(line)
    if cmd["op"] == "quit":
        break
    if cmd["op"] == "tts":
        out.write("@@" + json.dumps({"progress": 0.5, "message": "falando"}) + "\n"); out.flush()
        open(cmd["conds"], "wb").write(b"x")
        with wave.open(cmd["out"], "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000)
            w.writeframes(b"".join(struct.pack("<h", int(8000*math.sin(i/9))) for i in range(24000 * len(cmd["chunks"]))))
    out.write("@@" + json.dumps({"ok": True}) + "\n"); out.flush()
'''


def test_clone_protocol_and_video(monkeypatch):
    eng = TMP / "engine"
    eng.mkdir()
    (eng / "clone_worker.py").write_text(FAKE_WORKER, encoding="utf-8")
    monkeypatch.setattr(clone_runner, "ENGINE_DIR", eng)
    monkeypatch.setattr(clone_runner, "python_path", lambda: Path(sys.executable))
    who = {"ip": "127.0.0.1"}
    p = profiles.create_profile("local", tone_wav(TMP / "v2.wav", 10), "Voz autorizada", "authorized", "Ana", True, who)
    seen: list[str] = []
    res = studio.synthesize("Primeira frase. Segunda frase!", TMP / "clone.mp3", p["ref"], "local",
                            progress=lambda v, m=None: seen.append(m or ""))
    clone_runner.stop()
    assert res["consent_ids"] and "clone" in res["engines"]
    assert "consentimento" in tags(res["path"])["comment"]
    assert (profiles.get_profile("local", p["id"])["dir"] / "conds.pt").is_file()
    assert any("falando" in s for s in seen)

    video = TMP / "video.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=25:d=1.5",
                    "-f", "lavfi", "-i", "sine=f=440:d=1.5", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", str(video)], check=True)
    for mode in ("mix", "replace"):
        out = TMP / f"v_{mode}.mp4"
        studio.apply_to_video(video, res["path"], out, mode, at=1.0, info=res)
        meta = ffmpeg.probe(out)
        assert meta["has_audio"] and meta["duration"] >= 2.0   # video estendido ate a voz terminar
        assert tags(out).get("synthetic_voice") == "true"


def test_api_routes(monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app

    monkeypatch.setattr(engines, "synth_piper", fake_piper)
    monkeypatch.setattr(engines, "piper_downloaded", lambda name: True)
    with TestClient(app) as c:
        cat = c.get("/api/voice/catalog").json()
        assert any(v["engine"] == "piper" for v in cat["voices"]) and "own" in cat["consent"]["texts"]
        assert cat["clone"]["installed"] in (True, False)
        r = c.post("/api/voice/preview", json={"voice": "piper:pt_BR-faber-medium"}).json()
        assert r["audio"].startswith("/files/outputs/voz/")
        assert c.post("/api/voice/preview", json={"voice": "clone:000000000000"}).status_code == 400
        assert c.post("/api/voice/tts", json={"text": "oi", "voice": "piper:nao-existe"}).status_code == 400
        wav = tone_wav(TMP / "up.wav", 9)
        bad = c.post("/api/voice/profiles", files={"file": ("a.wav", wav.read_bytes(), "audio/wav")},
                     data={"consent_kind": "own", "speaker_name": "Eu"})
        assert bad.status_code == 400
        ok = c.post("/api/voice/profiles", files={"file": ("a.wav", wav.read_bytes(), "audio/wav")},
                    data={"consent_kind": "own", "speaker_name": "Eu", "consent_accepted": "true", "name": "Teste"})
        assert ok.status_code == 200, ok.text
        vid = ok.json()["id"]
        assert c.get(f"/api/voice/profiles/{vid}/sample").status_code == 200
        # a amostra nao vaza pela rota publica de arquivos
        assert c.get(f"/files/voices/local/{vid}/sample.wav").status_code == 404
        assert c.put("/api/voice/settings", json={"default_voice": f"clone:{vid}"}).status_code == 200
        opts = c.get("/api/youtube/options").json()
        assert opts["tts_default"] == f"clone:{vid}" and f"clone:{vid}" in opts["tts_voices"]
        assert c.delete(f"/api/voice/profiles/{vid}").status_code == 200
        assert config.DATA_DIR.exists()
