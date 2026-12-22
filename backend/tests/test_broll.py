"""B-roll pela fala: temas da transcricao -> imagens, motions e efeitos sonoros no tempo certo."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_broll_"))
os.environ.setdefault("CLIPFORGE_LOGIN", "off")
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from PIL import Image  # noqa: E402

from app import config, db  # noqa: E402
from app.core import ffmpeg, media, sfx  # noqa: E402
from app.modules import captions  # noqa: E402
from app.modules.autoedit import broll, motion  # noqa: E402
from app.modules.autoedit import pipeline as ae  # noqa: E402
from app.modules.youtube import pipeline as yt  # noqa: E402
from app.modules.youtube import styles  # noqa: E402

from test_pipelines import Ctx, make_video  # noqa: E402

FALA = ("Você está perdendo dinheiro todo mês? O problema é que ninguém te mostra o passo a passo. "
        "Com esse método simples meus clientes dobraram as vendas em 30 dias. "
        "Hoje custa só R$ 97 e tem garantia de 7 dias. "
        "São as últimas vagas, então clique no link da bio agora! "
        "Seu negócio no celular, com mais tempo livre e sucesso de verdade.")


def words_from(text: str, step: float = 0.42, pause: float = 0.7) -> list[dict]:
    ws, t = [], 0.3
    for w in text.split():
        ws.append({"w": w, "s": round(t, 3), "e": round(t + step * 0.85, 3), "p": 0.95})
        t += step
        if w[-1] in ".?!":
            t += pause
    return ws


def transcript(words: list[dict], dur: float) -> dict:
    segs, cur = [], []
    for w in words:
        cur.append(w)
        if w["w"][-1] in ".?!":
            segs.append({"s": cur[0]["s"], "e": cur[-1]["e"], "text": " ".join(x["w"] for x in cur), "words": cur})
            cur = []
    if cur:
        segs.append({"s": cur[0]["s"], "e": cur[-1]["e"], "text": " ".join(x["w"] for x in cur), "words": cur})
    return {"language": "pt", "duration": dur, "model": "fake", "segments": segs}


def test_plan_temas_no_tempo_da_palavra():
    ws = words_from(FALA)
    ev = broll.plan(ws, ws[-1]["e"] + 1, {"density": 1.0})
    topics = [e["topic"] for e in ev]
    assert "cta" in topics and "numero" in topics and "dinheiro" in topics
    by = {e["topic"]: e for e in ev}
    assert by["numero"]["label"] == "R$ 97" and by["numero"]["sfx"] == "cash"
    assert by["cta"]["label"] == "LINK DA BIO" and by["cta"]["sfx"] == "click"
    # o evento comeca na palavra falada (80 ms antes, para a imagem "chegar" junto)
    link = next(w for w in ws if w["w"] == "link")
    assert abs(by["cta"]["t"] - (link["s"] - 0.08)) < 1e-6
    # sem sobreposicao e com espaco minimo
    for a, b in zip(ev, ev[1:]):
        assert a["e"] <= b["t"] and b["t"] - a["t"] >= 1.8
    # densidade baixa = menos imagens
    assert len(broll.plan(ws, 60, {"density": 0.2})) < len(ev)


def test_numeros_e_falsos_positivos():
    ws = words_from("Eu vendi 50 por cento a mais em 2024 com 3 dicas e 10 mil reais realmente.")
    labels = [broll._number_label(ws, i) for i in range(len(ws))]
    assert "50%" in labels and "R$ 10 MIL" in labels
    assert "2024" not in labels and "3" not in labels
    # "realmente" nao e dinheiro ("real" so conta como palavra inteira)
    assert not any(f["topic"] == "dinheiro" and f["label"] == "REALMENTE"
                   for f in broll.match_topics(ws, list(range(len(ws)))))


def test_marketing_detectado():
    assert styles.detect_style(words_from(FALA), 30)[0] == "marketing"


def test_biblioteca_local_e_cartoes(tmp_path, monkeypatch):
    lib = tmp_path / "broll"
    (lib / "dinheiro").mkdir(parents=True)
    Image.new("RGB", (1600, 900), (20, 160, 60)).save(lib / "dinheiro" / "notas de cem.jpg")
    monkeypatch.setattr(config, "BROLL_DIR", lib)
    ws = words_from(FALA)
    ev = broll.plan(ws, ws[-1]["e"] + 1, {"density": 1.0})
    ready = broll.prepare(ev, {"cards": True}, tmp_path, 1280, 720)
    src = {e["topic"]: e for e in ready}
    assert src["dinheiro"]["source"] == "biblioteca" and src["dinheiro"]["display"] == "full"
    assert src["cta"]["source"] == "gerado" and src["cta"]["display"] == "card"
    card = Image.open(src["cta"]["input"]["path"])
    assert card.mode == "RGBA" and card.width < 1280
    zooms, shakes = broll.motion_entries(ready, 30)
    assert zooms and all(z["ramp"] > 0 for z in zooms)
    assert "sin(" in motion.zoompan_filter(zooms, 1280, 720, 30, [{"s": 1, "e": 1.4, "a": 0.012}])


@pytest.fixture(scope="module")
def marketing_video():
    from app.core.luts import ensure_luts

    db.init_db()
    ensure_luts()
    sfx.ensure_sfx()
    ws = words_from(FALA)
    dur = int(ws[-1]["e"] + 2)
    src = TMP / "mkt.mp4"
    make_video(src, 1280, 720, dur)
    meta = media.register_file(src, "video marketing.mp4")
    captions.transcript_path(meta["id"]).write_text(json.dumps(transcript(ws, dur)), encoding="utf-8")
    return meta


def test_novos_sfx():
    sfx.ensure_sfx()
    for n in ("cash", "tick", "alarm", "notify", "sparkle"):
        assert ffmpeg.probe(sfx.path(n))["duration"] > 0.1


def test_autoedit_com_broll(marketing_video, tmp_path, monkeypatch):
    lib = tmp_path / "broll"
    (lib / "crescimento").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "testsrc=s=640x360:r=25:d=5", "-c:v", "libx264", "-preset", "ultrafast",
                    str(lib / "crescimento" / "grafico vendas.mp4")], check=True)
    Image.new("RGB", (1200, 800), (200, 180, 20)).save(lib / "dinheiro.jpg")
    monkeypatch.setattr(config, "BROLL_DIR", lib)
    job = db.create_job("autoedit", {})
    res = ae.job_autoedit(Ctx(job["id"]), {"media_id": marketing_video["id"], "options": {
        "silence": {"enabled": False}, "broll": {"enabled": True, "density": 1.0},
        "captions": {"enabled": True}, "title": {"text": "Venda mais", "duration": 2}}})
    rep = res["report"]
    assert len(rep["broll"]) >= 4 and rep["sfx"] >= 3
    assert {e["source"] for e in rep["broll"]} >= {"biblioteca", "gerado"}
    assert all(e["t"] >= 2.4 for e in rep["broll"])     # nao cobre o titulo
    out = config.DATA_DIR / res["video"].removeprefix("/files/").split("?")[0]
    info = ffmpeg.probe(out)
    assert info["has_audio"] and abs(info["duration"] - rep["output_duration"]) < 0.3
    # no meio de um b-roll em tela cheia a imagem nao e o testsrc2 original
    full = next(e for e in rep["broll"] if e.get("display") == "full")
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-ss", f"{(full['t'] + full['e']) / 2:.2f}", "-i", str(out),
                          "-frames:v", "1", "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    assert len(raw) == 3


def test_autoedit_so_sons_e_trilha(marketing_video):
    """Preset "Dinamico" da tela: efeitos sonoros e motions sem imagem por cima, com trilha."""
    job = db.create_job("autoedit", {})
    res = ae.job_autoedit(Ctx(job["id"]), {"media_id": marketing_video["id"], "options": {
        "silence": {"enabled": False}, "music": {"enabled": True, "mood": "calmo"},
        "broll": {"enabled": True, "visual": False, "sfx": True, "motion": True}}})
    rep = res["report"]
    assert rep["sfx"] >= 1 and rep["music"].startswith("clipforge-calmo")
    assert not any(e.get("display") for e in rep["broll"])
    info = ffmpeg.probe(config.DATA_DIR / res["video"].removeprefix("/files/").split("?")[0])
    assert info["has_audio"] and abs(info["duration"] - rep["output_duration"]) < 0.3


def test_youtube_marketing(marketing_video, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "BROLL_DIR", tmp_path / "vazio")
    job = db.create_job("youtube_edit", {})
    res = yt.job_youtube_edit(Ctx(job["id"]), {"media_id": marketing_video["id"], "style": "auto",
                                               "thumbnail": {"enabled": False}, "music": {"enabled": False}})
    assert res["style"] == "marketing"
    rep = res["report"]
    assert rep["broll"] and all(e["source"] == "gerado" for e in rep["broll"])
    sounds = {e["sound"] for e in res["sfx_events"]}
    assert "cash" in sounds or "click" in sounds
    # o som do tema cai no segundo da palavra
    cta = next(e for e in rep["broll"] if e["topic"] == "cta")
    assert any(abs(s["t"] - cta["t"]) < 0.01 for s in res["sfx_events"])
