"""Roteiro pela fala (template adaptado a historia) e remocao de legenda queimada."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="clipforge_story_"))
os.environ.setdefault("CLIPFORGE_LOGIN", "off")
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))
os.environ.setdefault("CLIPFORGE_LLM", "off")

from PIL import Image  # noqa: E402

from app import config  # noqa: E402
from app.core import burned_subs, storyboard, subtitles  # noqa: E402

from test_broll import words_from  # noqa: E402
from test_pipelines import fake_transcript, make_video  # noqa: E402

FALA = ("Quando eu comecei a vender, eu fazia o que todo mundo faz: pedi indicação, procurar no Google, "
        "mandar mensagem e esperar. Eu fechava um cliente por mês. Mas quando eu comecei a postar vídeo curto "
        "todo dia, tudo mudou. Primeiro, eu mostro o problema do cliente. Segundo, eu mostro o resultado. "
        "Terceiro, chamo para o direct. Hoje eu fecho 30 clientes por mês.")
LAYERS = json.loads((config.TEMPLATES_DIR / "split-duplo-lista.json").read_text(encoding="utf-8"))["layers"]


def test_lista_da_fala():
    ws = words_from("Eu fazia assim: pedi indicação, procurar no Google, mandar mensagem e esperar. Nada.")
    items = storyboard.extract_list(ws)
    assert [i["text"] for i in items] == ["Pedi indicação", "Procurar no Google", "Mandar mensagem", "Esperar"]
    pedi = next(w for w in ws if w["w"] == "pedi")
    assert items[0]["t"] == pedi["s"]
    ords = storyboard.extract_list(words_from(FALA))
    assert [i["text"] for i in ords] == ["Eu mostro o problema", "Eu mostro o resultado", "Chamo para o direct"]


def test_comparacao_e_numeros():
    ws = words_from(FALA)
    c = storyboard.compare(ws, ws[-1]["e"])
    assert (c["left"]["stat"], c["left"]["sub"]) == ("1", "cliente")
    assert (c["right"]["stat"], c["right"]["sub"]) == ("30", "clientes")
    mas = next(w for w in ws if w["w"] == "Mas")
    assert c["right"]["at"] <= mas["s"] and c["left"]["at"] < c["right"]["at"]
    assert storyboard.short_stat("10 MIL REAIS") == ("10K", "reais")
    assert storyboard._value("10.000") == 10000


def test_template_preenchido_pela_fala():
    ws = words_from(FALA)
    out = config.DATA_DIR / "outputs" / "story"
    out.mkdir(parents=True, exist_ok=True)
    r = storyboard.build(ws, ws[-1]["e"] + 0.5, LAYERS, {"stats": [{}, {"label": "Meu jeito"}]}, out, "c1")
    c = r["content"]
    assert c["list"][0] == "Eu mostro o problema" and len(c["listTimes"]) == 3
    assert c["stats"][1]["label"] == "Meu jeito"            # o que o usuario escreveu vence
    assert c["stats"][0]["stat"] == "1" and c["stats"][1]["stat"] == "30"
    for s in c["stats"]:
        p = config.DATA_DIR / s["image"].removeprefix("/files/")
        assert Image.open(p).size == (600, 720)
    assert {e["sound"] for e in r["sfx"]} >= {"pop", "whoosh"}
    assert r["story"]["beats"][0]["what"] == "Gancho"
    # roteiro nos outros templates de motion
    layers = [{"type": "scriptCard", "lines": 5}, {"type": "neonIcons"}, {"type": "neonTitle"}]
    r2 = storyboard.build(ws, 40, layers, {}, out, "c2")
    assert len(r2["content"]["script"]["lines"]) == 5 and r2["content"]["icons"]


def test_legenda_queimada():
    d = TMP / "subs"
    d.mkdir()
    make_video(d / "plain.mp4", 1280, 720, 24)
    words = [w for s in fake_transcript(24)["segments"] for w in s["words"]]
    (d / "old.ass").write_text(subtitles.to_ass(subtitles.build_blocks(words, 3, 22), 1280, 720, {"preset": "viral"}),
                               encoding="utf-8")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", "plain.mp4", "-vf", "ass=old.ass", "-c:a", "copy",
                    "subs.mp4"], cwd=d, check=True)
    assert burned_subs.detect(d / "plain.mp4") is None
    box = burned_subs.detect(d / "subs.mp4")
    assert box and box["where"] == "baixo" and 420 < box["y"] < 560 and box["x"] + box["w"] / 2 > 500
    assert burned_subs.clean_filter(box).startswith("delogo=")
