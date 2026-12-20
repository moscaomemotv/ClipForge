"""Diretor de Edicao automatico: regras do scene_planner, contrato do timeline.json e render com cenas."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_dir_"))
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from app.core import scene_planner as sp  # noqa: E402
from app.core import templates, theme  # noqa: E402

ROTEIRO = ("Você está perdendo dinheiro no Instagram? Existem 3 coisas que mudam tudo: constância, gancho forte e "
           "chamada clara. Primeiro, poste todo dia. Segundo, use legendas grandes. Terceiro, responda os comentários. "
           "Antes eu tinha 200 seguidores, depois de aplicar isso cheguei a 50 mil seguidores em três meses. "
           "Não faça dancinha sem estratégia. Esqueça os hashtags genéricos. "
           "O segredo é o funil de vendas, que me trouxe R$ 10 mil por mês. Vídeo curto é melhor que vídeo longo para começar.")


def words_of(text: str, t0: float = 0.0) -> list[dict]:
    out, t = [], t0
    for w in text.split():
        d = max(0.18, len(w) * 0.055)
        out.append({"w": w, "s": round(t, 2), "e": round(t + d, 2)})
        t += d + 0.08
        if w[-1] in ".!?":
            t += 0.5
    return out


WORDS = words_of(ROTEIRO)
DUR = WORDS[-1]["e"] + 0.5


def kinds(tl):
    return [s["type"] for s in tl["scenes"]]


def test_tema_vem_do_template():
    th = theme.from_template(templates.get("dark-grid-neon"))
    assert th["background"] == "grid-dark" and th["palette"]["accent"] == "#8B5CF6"
    assert th["fonts"]["serif"] == "Instrument Serif" and th["sfx_pack"] in theme.SFX_PACKS
    clean = theme.from_template(templates.get("minimalista-clean"))
    assert clean["background"] == "clean" and clean["sfx_pack"] == "suave"
    # bloco "theme" no JSON sobrescreve o que foi derivado
    over = theme.from_template({**templates.get("hormozi-impacto"), "theme": {"background": "grid-light", "palette": {"accent": "#FF0000"}}})
    assert over["background"] == "grid-light" and over["palette"]["accent"] == "#FF0000"


def test_regras_da_fala():
    tl = sp.plan(WORDS, DUR, "equilibrada", theme=theme.from_template(templates.get("hormozi-impacto")))
    ks = kinds(tl)
    assert ks[0] == "hook" and tl["scenes"][0]["start"] == 0 and tl["scenes"][0]["end"] <= 4.0
    lst = next(s for s in tl["scenes"] if s["type"] == "list")
    assert [i["text"] for i in lst["data"]["items"]] == ["Poste todo dia", "Use legendas grandes", "Responda os comentários"]
    prim = next(w for w in WORDS if w["w"].startswith("Primeiro"))
    assert lst["data"]["items"][0]["t"] == pytest.approx(prim["s"], abs=0.01)   # entra no segundo exato da fala
    assert all(x["sound"] for x in lst["sfx"]) and len(lst["sfx"]) == 3
    neg = next(s for s in tl["scenes"] if s["type"] == "negation")
    assert neg["data"]["strike"].lower().startswith("dancinha") and neg["sfx"][0]["sound"] == "pen"
    cmps = [s for s in tl["scenes"] if s["type"] == "compare"]
    assert any(c["data"]["left"]["label"] == "Antes" and c["data"]["right"]["stat"] == "50K" for c in cmps)
    vs = next(c for c in cmps if "melhor" in c["reason"])
    assert vs["data"]["right"]["label"].lower() == "vídeo curto" and vs["data"]["left"]["label"].lower() == "vídeo longo"
    # cenas nunca se sobrepoem e ficam dentro do video
    for a, b in zip(tl["scenes"], tl["scenes"][1:]):
        assert a["end"] <= b["start"]
    assert tl["scenes"][-1]["end"] <= DUR


def test_intensidade_controla_densidade():
    n = {i: len(sp.plan(WORDS, DUR, i)["scenes"]) for i in sp.INTENSITIES}
    assert n["sutil"] <= n["equilibrada"] <= n["dinamica"]
    assert n["sutil"] <= 1 + round(5 * DUR / 60)
    z_sutil = max(e["z"] for e in sp.zoom_events(sp.plan(WORDS, DUR, "sutil")))
    z_din = max(e["z"] for e in sp.zoom_events(sp.plan(WORDS, DUR, "dinamica")))
    assert z_sutil < z_din


def test_modo_roteiro_cobre_tudo():
    tl = sp.plan(WORDS, DUR, "equilibrada", mode="script")
    assert tl["source"] == "script" and "image" in kinds(tl)
    imgs = [s for s in tl["scenes"] if s["type"] == "image"]
    assert all(s["end"] - s["start"] <= 6.5 for s in imgs)
    assert all({"query", "image", "kenburns"} <= set(s["data"]) for s in imgs)
    for a, b in zip(tl["scenes"], tl["scenes"][1:]):
        assert b["start"] - a["end"] < 1.2      # sem buracos pequenos
    covered = sum(s["end"] - s["start"] for s in tl["scenes"])
    assert covered >= DUR * 0.85


def test_contrato_e_edicao():
    tl = sp.plan(WORDS, DUR, "equilibrada")
    assert {"version", "source", "duration", "fps", "format", "intensity", "theme", "scenes"} <= set(tl)
    for s in tl["scenes"]:
        assert {"id", "type", "start", "end", "text", "keyword", "data", "zoom", "sfx", "enabled"} <= set(s)
        assert s["type"] in sp.SCENE_TYPES and s["zoom"] in sp.ZOOMS
    json.dumps(tl)   # serializavel
    neg = next(s for s in tl["scenes"] if s["type"] == "negation")
    lst = next(s for s in tl["scenes"] if s["type"] == "list")
    edits = [{"id": s["id"], "type": s["type"], "enabled": s["id"] != neg["id"]} for s in tl["scenes"]]
    edits = [{**e, "type": "keyword"} if e["id"] == lst["id"] else e for e in edits]
    out = sp.apply_edits(tl, edits, WORDS)
    assert next(s for s in out["scenes"] if s["id"] == neg["id"])["enabled"] is False
    k = next(s for s in out["scenes"] if s["id"] == lst["id"])
    assert k["type"] == "keyword" and k["data"]["label"] and k["reason"] == "Editado por você"
    assert all(s["id"] != neg["id"] for s in sp.for_render(out)["scenes"])
    assert all(e["t"] < neg["start"] or e["t"] > neg["end"] for e in sp.sfx_events(out))
    bad = sp.validate({"duration": 5, "scenes": [{"type": "xx"}, {"type": "hook", "start": 1, "end": 9, "zoom": "?"}]})
    assert len(bad["scenes"]) == 1 and bad["scenes"][0]["end"] == 5 and bad["scenes"][0]["zoom"] == "none"


def test_render_com_diretor():
    """Corte renderizado pelo Diretor: timeline salva, zoom/SFX da timeline, camadas fixas do template fora."""
    from app import db, worker
    from app.core import ffmpeg, media, motion_engine
    from app.core.luts import ensure_luts
    from app.core.sfx import ensure_sfx
    from app.modules import captions
    from app.modules.clips import pipeline as clips

    class Ctx(worker.JobContext):
        def progress(self, value, message=None):
            pass

    db.init_db()
    ensure_luts()
    ensure_sfx()
    src = TMP / "d.mp4"
    dur = 14
    a = "0.25*sin(2*PI*180*t)*(1+0.5*sin(2*PI*3*t))"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=1280x720:r=30:d={dur}",
                    "-f", "lavfi", "-i", f"aevalsrc='{a}':s=48000:d={dur}", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", "-shortest", str(src)], check=True)
    meta = media.register_file(src, "diretor.mp4")
    txt = ("Três dicas rápidas. Primeiro, durma bem. Segundo, beba água. Não faça dieta maluca. "
           "Antes eu pesava 90 quilos, depois cheguei a 75 quilos.")
    ws = words_of(txt, 0.2)
    tr = {"language": "pt", "duration": dur, "model": "fake",
          "segments": [{"s": ws[0]["s"], "e": ws[-1]["e"], "text": txt, "words": [{**w, "p": 0.9} for w in ws]}]}
    captions.transcript_path(meta["id"]).write_text(json.dumps(tr), encoding="utf-8")
    res = clips.job_clip_render(Ctx("dir-1"), {"media_id": meta["id"], "start": 0, "end": 12, "template": "split-duplo-lista",
                                               "title": "Emagreci sem sofrer", "director": {"intensity": "dinamica"}})
    from app.config import DATA_DIR
    out = DATA_DIR / res["video"].removeprefix("/files/")
    info = ffmpeg.probe(out)
    assert (info["width"], info["height"]) == (1080, 1920) and abs(info["duration"] - 12) < 0.5
    tl = res["timeline"]
    assert tl and tl["theme"]["id"] == "split-duplo-lista"
    assert {"hook", "list"} <= set(kinds(tl))
    assert res["scenes"] and res["sfx"] >= 3
    saved = json.loads((out.parent / "corte_editado.timeline.json").read_text(encoding="utf-8"))
    assert saved["scenes"] == tl["scenes"]
    flt = (out.parent / "corte_editado.filter").read_text(encoding="utf-8")
    assert "zoompan" in flt and "adelay" in flt
    if motion_engine.available() and (os.getenv("CLIPFORGE_CHROME") or os.getenv("CLIPFORGE_TEST_MOTION")):
        assert not res["warnings"]
        for t in (1.0, 4.0, 9.0):   # frames para olhar (gancho, lista, comparacao)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", str(out), "-frames:v", "1",
                            str(TMP / f"diretor_{t:.0f}.png")], check=True)
    # remover todas as cenas -> nada de camada nem SFX do Diretor
    off = [{"id": s["id"], "type": s["type"], "enabled": False} for s in tl["scenes"]]
    res2 = clips.job_clip_render(Ctx("dir-2"), {"media_id": meta["id"], "start": 0, "end": 12, "template": "split-duplo-lista",
                                                "director": {"intensity": "dinamica", "scenes": off}})
    assert res2["sfx"] == 0 and all(not s["enabled"] for s in res2["scenes"])
