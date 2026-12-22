"""Edicao automatica e legendas: cor que respeita o video, quebras de legenda, hesitacoes e figuras pela fala."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.core import subtitles
from app.modules.autoedit import broll, color, pipeline, silence


def ws(text: str, d: float = 0.4):
    return [{"w": w, "s": round(i * d, 3), "e": round(i * d + d * 0.9, 3)} for i, w in enumerate(text.split())]


def texts(blocks):
    return [" ".join(w["w"] for w in b["words"]) for b in blocks]


@pytest.mark.parametrize("luma,std", [(0.55, 0.23), (0.45, 0.18), (0.6, 0.28)])
def test_video_bem_exposto_nao_muda(luma, std):
    _, p = color.build_filter({"luma": luma, "contrast": std, "r": .5, "g": .5, "b": .5}, {}, Path("."))
    assert p["gamma"] == 1 and p["contrast"] == 1


def test_video_escuro_clareia():
    _, p = color.build_filter({"luma": 0.2, "contrast": 0.1, "r": .2, "g": .2, "b": .2}, {}, Path("."))
    assert p["gamma"] > 1.2 and p["contrast"] > 1.05


def test_simbolo_de_dinheiro_fica_junto():
    assert [w["w"] for w in subtitles.join_symbols(ws("ganhei R $ 500 e 50 % mais R $97 e R$ 10"))] == \
        "ganhei R$500 e 50% mais R$97 e R$10".split()


def test_sem_palavra_sozinha_no_fim_da_frase():
    got = texts(subtitles.build_blocks(ws("Hoje eu vou mostrar tudo isso agora."), 3, 22))
    assert got == ["Hoje eu vou", "mostrar tudo", "isso agora."]
    assert texts(subtitles.build_blocks(ws("Sim. Vamos lá."), 3, 22)) == ["Sim.", "Vamos lá."]
    assert all(len(b["words"]) == 1 for b in subtitles.build_blocks(ws("uma palavra por vez"), 1, 14))


def test_hesitacao_e_gaguejo():
    got = [w["w"] for w in silence.mark_fillers(ws("Hum, é, é muito muito bom não não mesmo")) if not w["filler"]]
    assert got == "é muito muito bom não não mesmo".split()


def test_figuras_para_qualquer_assunto():
    words = ws("Hoje vamos falar sobre o fundo do mar. As baleias cantam para conversar entre elas na água fria. "
               "Os polvos mudam de cor quando sentem perigo por perto. Alguns peixes fazem a própria luz no escuro total.")
    dur = words[-1]["e"] + 1
    ev = broll.plan_figures(words, dur, {"density": 0.9}, [])
    assert ev and all(e["topic"] == "figura" and e["e"] - e["t"] >= 1.4 for e in ev)
    assert all(a["e"] < b["t"] for a, b in zip(ev, ev[1:]))


def test_so_efeitos_sem_imagem(tmp_path):
    ev = broll.plan(ws("Você está perdendo dinheiro todo mês com esse problema grande aqui. E agora vamos ver mais."), 9, {})
    ready = broll.prepare(ev, {"visual": False}, tmp_path, 1080, 1920)
    assert ready and not any("input" in e for e in ready)
    assert broll.sfx_events(ready, 0.5)
    s = pipeline.zoom_sounds([{"t": 5.0, "sound": "ding"}], [1.0, 5.5, 12.0], 0.5)
    assert [e["sound"] for e in s] == ["swipe", "ding", "pop"]


def test_palavra_sem_duracao_nao_some_no_corte():
    from app.core.transcribe import remap_words

    words = [{"w": "$", "s": 25.12, "e": 25.42}, {"w": "500", "s": 25.42, "e": 25.42}, {"w": "por", "s": 25.42, "e": 26.0}]
    assert [w["w"] for w in remap_words(words, [(0, 4), (21.7, 27.9)])] == ["$", "500", "por"]
