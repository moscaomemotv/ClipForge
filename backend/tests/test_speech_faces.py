"""Transcricao com Parakeet (e a reserva Whisper), numeros em algarismos e detector de rosto.

Nenhum teste baixa modelo: o Parakeet e o Whisper sao trocados por falsos.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_speech_"))
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from app.core import numeros, parakeet, transcribe  # noqa: E402
from app.modules import captions  # noqa: E402
from app.modules.clips import reframe  # noqa: E402


def words(text: str, gap: float = 0.0) -> list[dict]:
    return [{"w": w, "s": i * (0.3 + gap), "e": i * (0.3 + gap) + 0.3, "p": 0.9} for i, w in enumerate(text.split())]


@pytest.mark.parametrize("spoken, written", [
    ("custa noventa e sete reais.", "custa 97 reais."),
    ("oitenta por cento, das pessoas", "80%, das pessoas"),
    ("economizei duzentos e cinquenta reais", "economizei 250 reais"),
    ("ganhei dez mil reais", "ganhei 10 mil reais"),
    ("foram dois mil e quinhentos clientes", "foram 2.500 clientes"),
    ("em dois mil e vinte e seis", "em 2026"),
    ("cento e vinte e cinco dias", "125 dias"),
    ("três por cento", "3%"),
    ("cinco milhões", "5 milhões"),
    ("três erros e um segredo", "três erros e um segredo"),
    ("mil vezes melhor", "mil vezes melhor"),
    ("entre dez e vinte", "entre 10 e 20"),
    ("vinte, trinta", "20, 30"),
    ("cinco e dez", "cinco e 10"),
    ("a segunda vez", "a segunda vez"),
])
def test_numeros(spoken, written):
    assert " ".join(w["w"] for w in numeros.digits(words(spoken))) == written


def test_numeros_mantem_o_tempo():
    out = numeros.digits(words("custa noventa e sete reais"))
    assert (out[1]["s"], out[1]["e"]) == pytest.approx((0.3, 1.2)) and out[2]["s"] == pytest.approx(1.2)
    out = numeros.digits(words("vinte e cinco", gap=1.0))       # pausa longa: nao e um numero so
    assert [w["w"] for w in out] == ["20", "e", "cinco"]


def test_palavras_a_partir_dos_pedacos():
    toks = [" O", "l", "á", ",", " tu", "do", " bem", "?", " Sim", "."]
    times = [0.0, 0.1, 0.2, 0.4, 1.4, 1.5, 1.7, 1.9, 2.5, 2.7]
    ws = parakeet.words_from_tokens(toks, times, [0.0] * 10, start=10.0, end=13.0)
    assert [w["w"] for w in ws] == ["Olá,", "tudo", "bem?", "Sim."]
    assert (ws[0]["s"], ws[0]["e"]) == (10.0, 10.4)             # termina na virgula, nao na proxima palavra
    assert ws[1]["e"] == 11.7 and ws[2]["e"] == 11.9
    assert all(a["e"] <= b["s"] for a, b in zip(ws, ws[1:]))
    assert [len(s) for s in parakeet.sentences(ws)] == [3, 1]


def test_espaco_sozinho_separa_palavras():
    ws = parakeet.words_from_tokens([" por", " ", "1", "0", " anos"], [0.0, 0.2, 0.2, 0.3, 0.5], None, 0.0, 1.0)
    assert [w["w"] for w in ws] == ["por", "10", "anos"]


def test_parakeet_usa_a_conta_exata(monkeypatch):
    """Sem esta opcao, processadores sem VNNI devolvem palavras sem sentido e nenhum erro."""
    import onnx_asr

    seen = {}
    monkeypatch.setattr(parakeet, "_model", None)
    monkeypatch.setattr(parakeet, "_download", lambda repo: "pasta")
    model = SimpleNamespace(with_vad=lambda vad, **k: SimpleNamespace(with_timestamps=lambda: "modelo"))
    monkeypatch.setattr(onnx_asr, "load_model", lambda *a, **k: seen.update(k) or model)
    monkeypatch.setattr(onnx_asr, "load_vad", lambda *a, **k: None)
    assert parakeet.load() == "modelo"
    assert seen["sess_options"].get_session_config_entry("session.x64quantprecision") == "1"


@pytest.fixture
def engines(monkeypatch):
    calls: list[str] = []

    class Whisper:
        def transcribe(self, path, **kw):
            calls.append("whisper")
            w = SimpleNamespace(word="oi", start=0.0, end=0.5, probability=1.0)
            return [SimpleNamespace(start=0.0, end=0.5, text="oi", words=[w])], SimpleNamespace(language="pt", duration=1.0)

    def fake(wav, duration, language, on_progress=None):
        calls.append("parakeet")
        return [{"s": 0.0, "e": 0.5, "text": "oi", "words": words("oi")}]

    monkeypatch.setattr(transcribe, "load_model", lambda size=None: Whisper())
    monkeypatch.setattr(transcribe, "SPEECH_MODEL", "parakeet")
    monkeypatch.setattr(parakeet, "transcribe", fake)
    monkeypatch.setattr(transcribe.ffmpeg, "probe", lambda p: {"duration": 1.0})
    monkeypatch.setattr(transcribe.ffmpeg, "extract_audio", lambda a, b: b)
    return calls


def test_escolha_do_modelo(engines):
    assert transcribe.transcribe("a.wav")["model"] == "parakeet"
    r = transcribe.transcribe("a.wav", initial_prompt="ClipForge")          # vocabulario: so o Whisper aceita
    assert r["model"] == transcribe.WHISPER_MODEL and r["requested"] == "parakeet"
    assert transcribe.transcribe("a.wav", language="ja")["model"] == transcribe.WHISPER_MODEL
    assert transcribe.transcribe("a.wav", "medium")["model"] == "medium"
    assert engines == ["parakeet", "whisper", "whisper", "whisper"]


def test_reserva_quando_o_parakeet_falha(engines, monkeypatch, tmp_path):
    def broken(*a, **k):
        raise RuntimeError("sem internet")

    monkeypatch.setattr(parakeet, "transcribe", broken)
    monkeypatch.setattr(captions.media, "source_path", lambda m: Path("a.mp4"))
    monkeypatch.setattr(captions.media, "media_dir", lambda m: tmp_path)
    for _ in range(2):                          # a 2a vez usa a transcricao salva, sem repetir o trabalho
        tr = captions.ensure_transcript("m", "parakeet", lambda v: None)
        assert tr["model"] == transcribe.WHISPER_MODEL
    assert engines == ["whisper"]


def test_yunet_carrega_e_respeita_os_limites(monkeypatch):
    assert reframe._yunet() is not None
    assert reframe.detect_faces(np.zeros((1080, 1920, 3), np.uint8)) == []

    class Net:
        def setInputSize(self, size):
            self.size = size

        def detect(self, img):
            assert (img.shape[1], img.shape[0]) == self.size == (640, 360)
            return 1, np.array([[-10, 20, 110, 100] + [0] * 11], np.float32)

    monkeypatch.setattr(reframe, "_yunet", lambda: Net())
    assert reframe.detect_faces(np.zeros((1080, 1920, 3), np.uint8)) == [(0, 60, 300, 300)]


def test_haar_de_reserva(monkeypatch):
    monkeypatch.setattr(reframe, "_yunet", lambda: None)
    monkeypatch.setattr(reframe, "_detect_haar", lambda f: [(1, 2, 3, 4)])
    assert reframe.detect_faces(np.zeros((10, 10, 3), np.uint8)) == [(1, 2, 3, 4)]
