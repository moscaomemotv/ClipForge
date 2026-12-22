"""Texto para Video com IA local: limpeza do roteiro colado, prompts, figuras em lote e quedas (sem baixar modelos)."""
from __future__ import annotations

import pytest

from app.core import local_ai
from app.modules.text2video import images, planner, project, script_text, writer

CHATGPT = """Claro! Aqui está o roteiro:

**Título: 3 Mistérios do Oceano** 🌊

**[Cena 1 – Abertura | Imagem: fundo do mar]**
**Narrador:** Você sabia que conhecemos mais a Lua do que o oceano?

### Mistério 1: O Bloop
*(som de suspense)*
**Narrador:** Em 1997, cientistas captaram um som muito alto.

#mistério #oceano
"""


def test_roteiro_colado_do_chatgpt_fica_so_com_a_fala():
    lines, title = script_text.parse(CHATGPT)
    assert title == "3 Mistérios do Oceano"
    assert lines == ["Você sabia que conhecemos mais a Lua do que o oceano?", "Em 1997, cientistas captaram um som muito alto."]


@pytest.mark.parametrize("text", ["10 a 15 pessoas entram por dia.", "10:30 da manhã ele saiu.", "2 - 3 vezes por semana já basta."])
def test_numeros_da_fala_nao_sao_marca_de_tempo(text):
    assert script_text.clean(text) == text


@pytest.mark.parametrize("text", ["[0:05] Oi gente.", "0:05 - 0:10 | Oi gente.", "0-3s: Oi gente.", "(3-8s) Oi gente."])
def test_marca_de_tempo_sai(text):
    assert script_text.clean(text) == "Oi gente."


def test_parse_shots():
    got = writer.parse_shots("1. Era uma noite => Foggy forest at night | dark forest\n**2.** \"Old lighthouse in a storm\" | storm lighthouse\nlixo\n3) abc")
    assert got == {1: ("Foggy forest at night", "dark forest"), 2: ("Old lighthouse in a storm", "storm lighthouse")}


def test_troca_de_cena_vai_para_o_fim_da_frase():
    ws = [{"w": w, "s": i * 0.5, "e": i * 0.5 + 0.4} for i, w in enumerate("Um navio sumiu no mar. Ninguém entrou, ninguém saiu dele.".split())]
    raw = [{"start": 0.0, "end": 3.0}, {"start": 3.0, "end": 5.0}]
    project.snap_to_sentences(raw, ws)
    assert raw[0]["end"] == raw[1]["start"] == 2.5
    raw = [{"start": 0.0, "end": 1.5}, {"start": 1.5, "end": 2.5}, {"start": 2.5, "end": 5.0}]
    assert [(s["start"], s["end"]) for s in project.snap_to_sentences(raw, ws)] == [(0.0, 2.5), (2.5, 5.0)]


def _project(monkeypatch, tmp_path, provider="ai"):
    monkeypatch.setattr(project, "ROOT", tmp_path / "t2v")
    p = project.new_project({"text": "x", "tone": "dark", "images": {"provider": provider}}, "local")
    p["scenes"] = [{"id": f"s{i}", "text": f"Cena número {i} do navio.", "type": "image", "start": 0, "end": 3} for i in range(3)]
    return p


def test_figuras_por_ia_em_lote(monkeypatch, tmp_path):
    p = _project(monkeypatch, tmp_path)
    assert p["images"]["style"] == "sombrio" and p["music"]["mood"] == "suspense"
    monkeypatch.setattr(local_ai, "problem", lambda k: None)
    monkeypatch.setattr(writer, "art_direct", lambda sc, *_a, **_k: [s.update(prompt="ship") for s in sc])
    calls = []

    def draw(jobs, vertical, progress=None):
        calls.append((len(jobs), vertical))
        for _, f, _ in jobs:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x")

    monkeypatch.setattr(local_ai, "draw", draw)
    assert project.fill_images(p) == []
    assert calls == [(3, True)] and len({s["image"]["file"] for s in p["scenes"]}) == 3
    old = p["scenes"][0]["image"]["file"]
    project.draw_scenes(p, p["scenes"][:1], again=True)
    assert p["scenes"][0]["image"]["file"] != old


def test_computador_fraco_usa_fotos_e_avisa(monkeypatch, tmp_path):
    p = _project(monkeypatch, tmp_path)
    monkeypatch.setattr(local_ai, "problem", lambda k: "Pouca memória.")
    monkeypatch.setattr(images, "search", lambda *a, **k: [])
    notes = project.fill_images(p)
    assert notes and "Pouca memória" in notes[0]
    assert all(s["image"]["source"] == "icon" for s in p["scenes"])
    title, text, origin = planner.expand_idea("editar vídeos")
    assert origin == "modelo" and len(text.split()) > 20


def test_cartao_sem_icone_generico():
    assert images.icon_for({"text": "Ninguém voltou de lá", "type": "hook"}) is None


def test_download_confere_e_continua(monkeypatch, tmp_path):
    import hashlib

    import httpx

    data = b"abcdefghij" * 1000
    monkeypatch.setitem(local_ai.SPECS, "text", {"name": "roteiro", "dir": "m", "repo": "a/b", "rev": "r", "ram": 0,
                                                 "files": {"m.bin": (len(data), hashlib.sha256(data).hexdigest())}})
    monkeypatch.setattr(local_ai.config, "LOCAL_AI_DIR", tmp_path)
    monkeypatch.setattr(local_ai.config, "LOCAL_AI", True)
    (tmp_path / "m").mkdir()
    (tmp_path / "m" / "m.bin.part").write_bytes(data[:4000])
    seen = []

    def handler(req):
        seen.append(req.headers.get("range"))
        return httpx.Response(206, content=data[4000:])

    real = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "stream", lambda m, u, **k: real.stream(m, u, headers=k["headers"]))
    local_ai.ensure("text")
    assert seen == ["bytes=4000-"] and (tmp_path / "m" / "m.bin").read_bytes() == data


def test_silencio_das_pontas_da_narracao_sai(tmp_path):
    import wave

    import numpy as np

    from app.modules.text2video import narration

    sr = narration.SR
    tone = (np.sin(np.arange(sr) / 20) * 9000).astype(np.int16)
    f = tmp_path / "a.wav"

    def make():
        with wave.open(str(f), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sr)
            w.writeframes(np.concatenate([np.zeros(sr // 4, np.int16), tone, np.zeros(sr, np.int16)]).tobytes())

    make()
    assert abs(narration.trim_silence(f, "Fim da frase.") - 0.2) < 0.03
    assert abs(narration.wav_seconds(f) - 1.29) < 0.04
    make()
    narration.trim_silence(f, "meio da")
    assert narration.wav_seconds(f) < 1.13
