"""Texto para Video: tempos por palavra, divisao em cenas, imagens offline e o render completo (sem internet)."""
from __future__ import annotations

import json
import math
import struct
import wave

import pytest

from app.modules.text2video import images, narration, planner, project, render

SCRIPT = """Você está perdendo dinheiro com vídeos longos demais.
Primeiro: corte os silêncios do começo.
Segundo: coloque legendas grandes e coloridas.
Não faça vídeos sem gancho nos primeiros segundos.
Antes eram 200 visualizações, depois mais de 10 mil.
Salve este vídeo e siga para mais dicas"""


def test_align_handles_split_and_missing_words():
    tokens = "Ganhe R$10 hoje, sem esforço!".split()
    spoken = [{"w": "Ganhe", "s": 0.0, "e": 0.3}, {"w": "R$", "s": 0.35, "e": 0.5}, {"w": "10", "s": 0.5, "e": 0.8},
              {"w": "hoje", "s": 0.85, "e": 1.1}, {"w": "esforço", "s": 1.4, "e": 1.9}]
    out = narration.align(tokens, spoken, 2.0)
    assert [w["w"] for w in out] == tokens
    assert out[1]["s"] == 0.35 and out[1]["e"] == 0.8          # "R$10" juntou duas palavras faladas
    assert 1.1 <= out[3]["s"] < out[4]["s"] == 1.4            # "sem" foi interpolada entre vizinhas
    assert all(a["s"] <= b["s"] for a, b in zip(out, out[1:]))


def test_scenes_are_3_to_6_seconds_and_classified():
    words = narration.estimate_words(project.clean_script(SCRIPT))
    tl = planner.local_plan(words, words[-1]["e"], "equilibrada", planner.theme_of(None), "", {"w": 1080, "h": 1920})
    kinds = [s["type"] for s in tl["scenes"]]
    assert kinds[0] == "hook" and "list" in kinds and "negation" in kinds and "compare" in kinds
    for a, b in zip(tl["scenes"], tl["scenes"][1:]):
        assert a["end"] == b["start"]                          # sem buracos
    assert all(1.5 <= s["end"] - s["start"] <= 7.5 for s in tl["scenes"])
    cmp_ = next(s for s in tl["scenes"] if s["type"] == "compare")
    assert cmp_["data"]["left"].lower().startswith("antes") and cmp_["data"]["right"].lower().startswith("depois")


def test_theme_card_offline(tmp_path):
    th = planner.theme_of({"id": "x", "accent": "#8B5CF6", "layers": [{"type": "darkGrid"}], "caption": {}})
    out = images.theme_card({"id": "s1", "text": "Ganhe mais dinheiro", "keyword": "DINHEIRO"}, th, 540, 960,
                            tmp_path / "c.jpg")
    assert out.is_file() and images.valid_image(out)


def _fake_tts(text, voice, cache_dir, owner="local", rate=0, pitch=0.0, progress=None):
    """Fala falsa (tom de 220 Hz) com o tempo de cada palavra, no formato do speak_scene."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = narration.scene_key(text, voice, rate, pitch)
    toks = text.split()
    secs = 0.32 * len(toks) + 0.2
    with wave.open(str(cache_dir / f"{key}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(narration.SR)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 220 * i / narration.SR)))
                               for i in range(int(secs * narration.SR))))
    return {"file": f"{key}.wav", "seconds": secs, "key": key, "engine": "edge", "voice": voice,
            "words": narration.scale_words(toks, secs)}


@pytest.mark.parametrize("fmt", ["9:16", "16:9"])
def test_plan_edit_and_render(tmp_path, monkeypatch, fmt):
    monkeypatch.setattr(project, "ROOT", tmp_path / "t2v")
    monkeypatch.setattr(narration, "speak_scene", _fake_tts)
    monkeypatch.setattr(images, "search", lambda *a, **k: [])           # sem internet: icone do tema

    class Ctx:
        job_id = f"t{fmt.replace(':', '')}"

        def progress(self, v, m=None):
            pass

        def sub(self, a, b, prefix=None):
            return lambda v, m=None: None

    from app.core import media, sfx
    monkeypatch.setattr(media, "OUTPUT_DIR", tmp_path / "out")
    monkeypatch.setattr(media, "DATA_DIR", tmp_path)
    sfx.ensure_sfx()
    res = project.job_plan(Ctx(), {"text": SCRIPT, "title": "Teste", "format": fmt, "template": "dark-grid-neon",
                                   "voice": {"ref": "edge:pt-BR-FranciscaNeural"}, "owner": "local",
                                   "music": {"enabled": False}})
    p = res["project"]
    assert len(p["scenes"]) >= 4 and all(s["image"]["source"] == "icon" for s in p["scenes"])
    # storyboard: edita o texto de uma cena e apaga outra
    full = project.load(p["id"])
    body = {"scenes": [{**s, "text": "Texto novo da cena." if i == 1 else s["text"]} for i, s in enumerate(full["scenes"][:-1])]}
    project.save(project.apply_edits(full, body))
    assert project.public(project.load(p["id"]))["scenes"][1]["stale"] is True
    out = project.job_render(Ctx(), {"project_id": p["id"], "owner": "local"})
    video = tmp_path / out["video"].removeprefix("/files/")
    from app.core import ffmpeg
    info = ffmpeg.probe(video)
    w, h = render.FORMATS[fmt]
    assert (info["width"], info["height"]) == (w, h) and info["has_audio"]
    assert abs(info["duration"] - out["duration"]) < 0.3
    tl = json.loads((tmp_path / out["timeline"].removeprefix("/files/")).read_text(encoding="utf-8"))
    assert tl["version"] == 1 and tl["format"] == {"w": w, "h": h} and len(tl["scenes"]) == len(body["scenes"])
    assert out["thumbnails"]
