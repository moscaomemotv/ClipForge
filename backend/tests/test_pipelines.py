"""Testes ponta a ponta dos 3 modulos com um video sintetico.

A transcricao e simulada (transcript.json falso) para o teste nao depender de
baixar o modelo do Whisper. Rode com:  uv run pytest -q
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_test_"))
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from app import db, worker  # noqa: E402
from app.core import ffmpeg, media, subtitles  # noqa: E402
from app.modules import captions  # noqa: E402
from app.modules.autoedit import pipeline as autoedit  # noqa: E402
from app.modules.clips import pipeline as clips  # noqa: E402

FRASES = ["Você sabia que ninguém te conta isso?", "O segredo é simples e funciona!",
          "Presta atenção nesse erro que custa dinheiro.", "Isso mudou minha vida de verdade.",
          "Agora vou te mostrar o passo a passo.", "Nunca faça isso no seu canal!"]


def make_video(path: Path, w: int, h: int, dur: int = 36) -> None:
    # fala simulada: 2 s de "voz" (tons) + 1 s de silencio, com ruido de fundo
    a = "0.25*sin(2*PI*180*t)*(1+0.5*sin(2*PI*3*t))*lt(mod(t,3),2)+0.002*(random(0)-0.5)"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "lavfi", "-i", f"testsrc2=s={w}x{h}:r=30:d={dur}",
                    "-f", "lavfi", "-i", f"aevalsrc='{a}':s=48000:d={dur}",
                    "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(path)],
                   check=True)


def fake_transcript(dur: int) -> dict:
    segs = []
    k = 0
    for start in range(0, dur, 3):
        words = FRASES[k % len(FRASES)].split()
        k += 1
        step = 1.9 / len(words)
        ws = [{"w": wd, "s": round(start + i * step, 3), "e": round(start + (i + 0.9) * step, 3), "p": 0.95}
              for i, wd in enumerate(words)]
        segs.append({"s": ws[0]["s"], "e": ws[-1]["e"], "text": " ".join(words), "words": ws})
    return {"language": "pt", "duration": dur, "model": "fake", "segments": segs}


class Ctx(worker.JobContext):
    def progress(self, value, message=None):
        pass


@pytest.fixture(scope="module")
def horizontal():
    from app.core.luts import ensure_luts

    db.init_db()
    ensure_luts()
    src = TMP / "h.mp4"
    make_video(src, 1280, 720)
    meta = media.register_file(src, "teste horizontal.mp4")
    captions.transcript_path(meta["id"]).write_text(json.dumps(fake_transcript(36)), encoding="utf-8")
    return meta


@pytest.fixture(scope="module")
def vertical():
    src = TMP / "v.mp4"
    make_video(src, 720, 1280, 15)
    meta = media.register_file(src, "teste vertical.mp4")
    captions.transcript_path(meta["id"]).write_text(json.dumps(fake_transcript(15)), encoding="utf-8")
    return meta


def _out(url: str) -> Path:
    from app.config import DATA_DIR

    return DATA_DIR / url.removeprefix("/files/")


def test_subtitles_formats():
    words = fake_transcript(6)["segments"][0]["words"]
    blocks = subtitles.build_blocks(words, 3, 22)
    assert blocks and all(len(b["words"]) <= 3 for b in blocks)
    assert "-->" in subtitles.to_srt(blocks) and subtitles.to_vtt(blocks).startswith("WEBVTT")
    for preset in subtitles.PRESETS:
        assert "Dialogue:" in subtitles.to_ass(blocks, 1080, 1920, {"preset": preset})


def test_captions(horizontal):
    mid = horizontal["id"]
    caps = captions.default_captions(mid, {"preset": "karaoke"})
    res = captions.job_captions_render(Ctx("x1"), {"media_id": mid, "blocks": caps["blocks"],
                                                   "style": {"preset": "pop"}})
    out = _out(res["video"])
    info = ffmpeg.probe(out)
    assert abs(info["duration"] - 36) < 0.5 and info["width"] == 1280
    assert _out(res["srt"]).read_text(encoding="utf-8").count("-->") > 10


def test_clips(horizontal):
    res = clips.job_clips(Ctx("x2"), {"media_id": horizontal["id"], "n_clips": 2, "min_dur": 8,
                                      "max_dur": 15, "reframe": "auto", "style": {"preset": "viral"}})
    assert len(res["clips"]) == 2
    for c in res["clips"]:
        info = ffmpeg.probe(_out(c["video"]))
        assert (info["width"], info["height"]) == (1080, 1920)
        assert 7 < info["duration"] < 17
        assert c["score"] > 0


def test_clips_vertical_source(vertical):
    res = clips.job_clip_render(Ctx("x3"), {"media_id": vertical["id"], "start": 1, "end": 9})
    info = ffmpeg.probe(_out(res["video"]))
    assert (info["width"], info["height"]) == (1080, 1920)


@pytest.mark.parametrize("tid", ["hormozi-impacto", "minimalista-clean", "podcast-split", "neon-cyber",
                                 "noticia-manchete", "vsl-dinamica"])
def test_clip_templates(horizontal, tid):
    from app.core import templates

    assert templates.get(tid), f"template {tid} nao carregou"
    res = clips.job_clip_render(Ctx("t-" + tid), {"media_id": horizontal["id"], "start": 2, "end": 10,
                                                   "template": tid, "title": "Ninguem te conta isso",
                                                   "motion": {"zoom": {"intensity": 1.2}}})
    info = ffmpeg.probe(_out(res["video"]))
    assert (info["width"], info["height"]) == (1080, 1920)
    assert abs(info["duration"] - 8) < 0.5
    assert res["mode"] == templates.get(tid)["reframe"] or res["mode"] == "center"


@pytest.mark.parametrize("tid", ["dark-grid-neon", "split-duplo-lista", "grafico-metas", "roteiro-wireframe"])
def test_clip_motion_templates(horizontal, tid, tmp_path):
    """Templates com camadas do Remotion (pula se o motor/Chrome nao estiver disponivel)."""
    from app.core import brands, motion_engine, templates

    if not motion_engine.available() or not (os.getenv("CLIPFORGE_CHROME") or os.getenv("CLIPFORGE_TEST_MOTION")):
        pytest.skip("motor de motion graphics indisponivel neste ambiente")
    t = templates.get(tid)
    assert t["layers"]
    from app import config

    logo = config.DATA_DIR / "assets"
    logo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=200x80", "-frames:v", "1",
                    str(logo / "logo.png")], check=True)
    b = brands.save({"name": "Teste", "logo": "/files/assets/logo.png", "lufs": -16})
    res = clips.job_clip_render(Ctx("m-" + tid), {"media_id": horizontal["id"], "start": 3, "end": 7, "template": tid,
                                                   "title": "Como o cerebro aprende", "brand_id": b["id"],
                                                   "content": {"list": ["Primeiro passo", "Segredo simples", "Nunca faca"]}})
    out = _out(res["video"])
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == (1080, 1920) and abs(info["duration"] - 4) < 0.5
    assert not res["warnings"]
    assert "[logo]" in (out.parent / "corte_editado.filter").read_text(encoding="utf-8")
    frame = TMP / f"{tid}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "2", "-i", str(out), "-frames:v", "1", str(frame)], check=True)
    assert frame.stat().st_size > 1000


def test_template_effects_and_save(tmp_path, monkeypatch):
    from app import config
    from app.core import templates
    from app.modules.clips import effects

    words = fake_transcript(12)["segments"][0]["words"] + fake_transcript(12)["segments"][2]["words"]
    for mode in ("punch", "pulse"):
        ev = effects.zoom_events(words, 12, {"mode": mode, "intensity": 1, "interval": 2})
        assert ev and all(e["e"] > e["s"] for e in ev)
        assert "zoompan" in effects.zoom_filter(ev, 1080, 1920, 30)
    assert effects.zoom_events(words, 12, {"mode": "none"}) == []
    st, evs = effects.hook_ass(templates.normalize_motion({"hook": {"enabled": True}})["hook"], "Titulo teste", 1080, 1920)
    assert st[0].startswith("Style: Hook") and "Hook" in evs[0]
    # salvar um template novo pela API interna
    monkeypatch.setattr(config, "TEMPLATES_DIR", tmp_path)
    t = templates.save({"id": "Meu Clone!", "name": "Clone", "caption": {"font": "Anton", "lixo": 1},
                        "motion": {"zoom": {"mode": "voar", "intensity": 99}}})
    assert t["id"] == "meu-clone" and (tmp_path / "meu-clone.json").exists()
    got = templates.get("meu-clone")
    assert got["caption"]["font"] == "Anton" and "lixo" not in got["caption"]
    assert got["motion"]["zoom"] == {"mode": "none", "intensity": 2.0, "interval": 3.0}


def test_autoedit(horizontal):
    res = autoedit.job_autoedit(Ctx("x4"), {"media_id": horizontal["id"], "options": {
        "captions": {"enabled": True, "style": {"preset": "highlight"}},
        "color": {"lut": "Quente.cube"},
        "title": {"text": "Teste ClipForge", "duration": 2}}})
    rep = res["report"]
    info = ffmpeg.probe(_out(res["video"]))
    # 12 pausas de ~1 s viram cortes: o video deve encolher
    assert rep["cuts"] >= 8 and rep["removed_seconds"] > 5
    assert abs(info["duration"] - rep["output_duration"]) < 0.3
    assert info["has_audio"]
    lufs = ffmpeg.measure_loudnorm(_out(res["video"]), "")
    assert lufs and abs(float(lufs["input_i"]) + 14) < 1.5


def test_autoedit_vertical_output(horizontal):
    res = autoedit.job_autoedit(Ctx("x5"), {"media_id": horizontal["id"], "options": {
        "output": {"format": "vertical"}, "silence": {"enabled": False}, "motion": {"enabled": False}}})
    info = ffmpeg.probe(_out(res["video"]))
    assert info["height"] > info["width"]


def teardown_module():
    if not os.getenv("CLIPFORGE_KEEP_TEST"):
        shutil.rmtree(TMP, ignore_errors=True)
    else:
        print(f"\nSaidas mantidas em {TMP}")


def test_camera_virtual_suave():
    """Camera parada com rosto tremendo, movimento suave quando a pessoa muda de lugar, corte seco na troca de cena."""
    import numpy as np

    from app.modules.clips import reframe

    fps, n = 30.0, 300
    samples = []
    for f in range(0, n, 5):
        t = f / fps
        if f >= 200:
            c = 0.2 + 0.01 * np.sin(t * 9)        # cena 2 (corte no frame 200)
        elif t < 3:
            c = 0.3 + 0.015 * np.sin(t * 11)      # tremendo: camera nao deve mexer
        else:
            c = 0.75                              # mudou de lugar: um movimento suave
        if f == 50:
            c = 0.95                              # deteccao falsa isolada: ignorar
        samples.append((f, c))
    a = reframe.Analysis(fps=fps, n_frames=n, width=1920, height=1080, samples=samples, cuts=[0, 200])
    t, c, cov = reframe.plan_camera(a, 0.3164)
    assert cov == 1.0
    assert np.ptp(c[:80]) < 1e-6                  # plano fixo no inicio (ignora tremor e a falsa)
    st = reframe.camera_stats(t, c, a.cuts)
    assert st["moves"] == 1 and st["max_step"] < 0.03   # um unico movimento, sem saltos
    assert abs(c[190] - 0.75) < 0.02 and abs(c[200] - 0.2) < 0.02   # corte seco na troca de cena
    assert np.ptp(c[200:]) < 1e-6


def test_zoom_suave():
    from app.modules.clips import effects

    words = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate("isso muda tudo! olha so isso? agora sim".split())]
    ev = effects.zoom_events(words, 6, {"mode": "punch", "intensity": 1, "interval": 1.5})
    assert ev and all(e["rin"] >= 0.2 and e["rout"] >= 0.4 for e in ev)
    assert all(b["s"] - a["e"] >= 0.7 for a, b in zip(ev, ev[1:]))   # sem sair e entrar de novo
    assert "drift" not in effects.zoom_filter(ev, 1080, 1920, 30)
    assert effects.zoom_events(words, 6, {"mode": "drift", "intensity": 1, "interval": 3})[0]["ramp"] == -2
    fl = effects.flash_filter(ev, 6, {"type": "flash", "intensity": 0.5}, 1.5)
    assert fl.startswith("eq=brightness=") and "exp(" in fl
