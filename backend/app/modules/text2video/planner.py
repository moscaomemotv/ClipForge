"""Divisao do roteiro em cenas (3 a 6 s) e o que cada cena mostra.

Usa o Diretor de Edicao (core/scene_planner.py, modo "script") quando ele existe no projeto; senao, usa as
regras locais abaixo, que geram o MESMO formato de timeline (docs/TIMELINE.md):

  {"version": 1, "source": "script", "duration", "fps": 30, "format": {"w","h"}, "intensity", "title",
   "theme": {...}, "scenes": [{"id","type","start","end","text","keyword","data","zoom","sfx","enabled","reason"}]}

No Texto para Video toda cena tem um fundo (imagem, video curto, icone do tema ou imagem de IA); o "type"
diz o elemento por cima (gancho, lista, comparacao, negacao, palavra-chave) e "image" = so a imagem.
"""
from __future__ import annotations

import logging
import re
from typing import Any

from ... import config
from ...core import local_ai, storyboard
from ..autoedit import broll
from . import writer

log = logging.getLogger("clipforge.t2v")

TYPES = ("hook", "list", "compare", "negation", "keyword", "image", "clean")
KENBURNS = ("in", "right", "out", "left")
INTENSITIES = ("sutil", "equilibrada", "dinamica")

ORD_RX = re.compile(r"\b(primeir[oa]|segund[oa]|terceir[oa]|quart[oa]|quint[oa]|sext[oa]|[1-9][ºª°]|passo|dica)\b", re.I)
CMP_RX = re.compile(r"\b(vs\.?|versus|melhor (do )?que|pior (do )?que|antes|depois|enquanto|ao inv[eé]s|em vez de|"
                    r"comparad[oa])\b", re.I)
NEG_RX = re.compile(r"\b(n[aã]o fa[cç]a|nunca|pare de|esque[cç]a|evite|sem |chega de|nada de|n[aã]o use|"
                    r"n[aã]o compre|n[aã]o cometa|erro)\b", re.I)
NUM_RX = re.compile(r"(R\$\s?)?\d+([.,]\d+)?\s?(%|mil|k|reais|dias|horas|minutos|anos|x)?", re.I)


# ------------------------------------------------------------------ tema visual (template)

def theme_of(tpl: dict[str, Any] | None) -> dict[str, Any]:
    """Paleta e fontes do template escolhido. Usa core.theme quando o Diretor de Edicao ja existe."""
    try:
        from ...core import theme as core_theme  # type: ignore[attr-defined]

        th = core_theme.from_template(tpl)
        if isinstance(th, dict) and th.get("id"):
            return _fill_theme(th, tpl)
    except Exception:  # noqa: BLE001 - modulo ainda nao existe / template sem tema
        pass
    return _fill_theme({}, tpl)


def _fill_theme(th: dict[str, Any], tpl: dict[str, Any] | None) -> dict[str, Any]:
    tpl = tpl or {}
    cap = tpl.get("caption") or {}
    layers = [layer.get("type") for layer in tpl.get("layers") or []]
    accent = th.get("accent") or tpl.get("accent") or cap.get("highlight") or "#22D3EE"
    bg = th.get("background") or ("grid" if "darkGrid" in layers else "dark")
    return {
        **th,
        "id": th.get("id") or tpl.get("id") or "padrao",
        "name": th.get("name") or tpl.get("name") or "Padrão",
        "accent": accent,
        "primary": th.get("primary") or cap.get("primary") or "#FFFFFF",
        "highlight": th.get("highlight") or cap.get("highlight") or accent,
        "font": th.get("font") or cap.get("font") or "Montserrat Black",
        "serif": th.get("serif") or "Instrument Serif",
        "background": bg,
        "bg_color": th.get("bg_color") or "#0B1020",
        "grid_color": th.get("grid_color") or next((layer.get("grid") for layer in tpl.get("layers") or []
                                                    if layer.get("type") == "darkGrid"), accent),
        "transition": th.get("transition") or ((tpl.get("motion") or {}).get("transition") or {}).get("type", "none"),
        "caption": cap,
    }


# ------------------------------------------------------------------ ideia curta -> roteiro

def expand_idea(idea: str, tone: str = "dark", seconds: int = 60,
                progress=lambda *_: None) -> tuple[str, str, str]:
    """Ideia curta -> (titulo, roteiro, origem). Ollama se ja estiver rodando no PC; senao a IA local do ClipForge
    (origem "ia"); se o computador nao aguentar, um roteiro-base para editar (origem "modelo")."""
    idea = re.sub(r"\s+", " ", idea or "").strip()
    if config.LLM_ENABLED:
        import httpx

        try:
            if httpx.get(f"{config.LLM_URL}/api/tags", timeout=1.0).status_code == 200:
                prompt = ("Escreva o roteiro de narração (português do Brasil, falado, frases curtas) de um vídeo curto "
                          f"de {seconds} segundos sobre a ideia abaixo. Tom: {writer.tone(tone)['voice']}. Comece com um gancho "
                          "forte de uma frase, não invente fatos e termine com uma chamada para ação. "
                          "Devolva só o texto falado, sem títulos, sem emojis e sem marcações.\n\n"
                          f"IDEIA: {idea[:600]}")
                r = httpx.post(f"{config.LLM_URL}/api/generate", timeout=config.LLM_TIMEOUT,
                               json={"model": config.LLM_MODEL, "prompt": prompt, "stream": False,
                                     "options": {"temperature": 0.6}})
                text = re.sub(r"[*#_`]+", "", (r.json().get("response") or "")).strip()
                if len(text.split()) >= 25:
                    return "", text, "ia"
        except Exception:  # noqa: BLE001 - sem Ollama = roteiro-base
            pass
    if not local_ai.problem("text"):
        title, text = writer.write_script(idea, tone, seconds, progress)
        return title, text, "ia"
    topic = idea.rstrip(".!?")
    low = topic[:1].lower() + topic[1:]
    script = (f"Você sabia que {low} pode mudar tudo? Fica até o final que eu te explico.\n"
              f"Primeiro: entenda o básico de {low} antes de sair fazendo.\n"
              f"Segundo: não faça tudo sozinho, use as ferramentas certas.\n"
              f"Terceiro: comece pequeno e repita todos os dias.\n"
              f"Antes parecia difícil, depois fica natural.\n"
              f"Salva esse vídeo e segue para mais dicas sobre {low}.")
    return "", script, "modelo"


# ------------------------------------------------------------------ roteiro -> cenas

def _director():
    try:
        from ...core import scene_planner  # type: ignore[attr-defined]

        return scene_planner if hasattr(scene_planner, "plan") else None
    except Exception:  # noqa: BLE001 - Diretor ainda nao instalado
        return None


def chunks(words: list[dict[str, Any]], min_s: float = 3.0, max_s: float = 6.0) -> list[tuple[int, int]]:
    """Grupos de palavras [a, b) de 3 a 6 s, cortando de preferencia no fim de frase (ou na virgula)."""
    out: list[tuple[int, int]] = []
    a = 0
    for i, w in enumerate(words):
        dur = w["e"] - words[a]["s"]
        end_sentence = w["w"][-1] in ".!?…" or "\n" in w.get("raw", "")
        comma = w["w"][-1] in ",;:"
        nxt = words[i + 1]["e"] - words[a]["s"] if i + 1 < len(words) else 0
        if (end_sentence and dur >= min_s * 0.8) or (comma and dur >= min_s and nxt > max_s) or nxt > max_s + 0.6:
            out.append((a, i + 1))
            a = i + 1
    if a < len(words):
        out.append((a, len(words)))
    # cena muito curta no fim (ou frase solta) gruda na anterior, se couber
    merged: list[tuple[int, int]] = []
    for c in out:
        if merged:
            pa = merged[-1][0]
            this = words[c[1] - 1]["e"] - words[c[0]]["s"]
            both = words[c[1] - 1]["e"] - words[pa]["s"]
            if this < 1.6 and both <= max_s + 1.5:
                merged[-1] = (pa, c[1])
                continue
        merged.append(c)
    return merged


def classify(text: str, index: int) -> tuple[str, str]:
    if index == 0:
        return "hook", "gancho (primeiros segundos)"
    if ORD_RX.search(text):
        return "list", "enumeração na fala"
    if NEG_RX.search(text):
        return "negation", "negação / quebra de objeção"
    if CMP_RX.search(text):
        return "compare", "comparação na fala"
    if NUM_RX.search(text) and re.search(r"\d", text):
        return "keyword", "número dito na fala"
    return "image", "cena normal com imagem"


def query_for(ws: list[dict[str, Any]], keyword: str) -> tuple[str, str]:
    """(busca em portugues, busca em ingles) para os bancos de imagem."""
    topics = broll.match_topics(ws, list(range(len(ws)))) if ws else []
    en = ""
    for f in sorted(topics, key=lambda f: -broll.TOPICS[f["topic"]]["prio"]):
        if broll.TOPICS[f["topic"]].get("en"):
            en = broll.TOPICS[f["topic"]]["en"]
            break
    cands = [storyboard._clean(w["w"]).lower() for w in ws
             if storyboard._n(w["w"]) not in storyboard.STOP and len(storyboard._n(w["w"])) > 3]
    cands.sort(key=len, reverse=True)
    pt = " ".join(dict.fromkeys([keyword.lower()] + cands[:1])).strip() if keyword else " ".join(cands[:2])
    return pt[:60], en


def _data_for(kind: str, ws: list[dict[str, Any]], text: str, start: float) -> dict[str, Any]:
    if kind == "hook":
        return {"title": storyboard.compress(ws, 6)}
    if kind == "list":
        m = ORD_RX.search(text)
        rest = [w for w in ws if not ORD_RX.fullmatch(storyboard._clean(w["w"]).lower() or "-")]
        return {"items": [{"text": storyboard.compress(rest, 4), "t": start}], "marker": m.group(0) if m else ""}
    if kind == "compare":
        # corta no marcador de comparacao que nao esta no comeco ("Antes X, depois Y" corta no "depois")
        cuts = [len(text[:m.start()].split()) for m in CMP_RX.finditer(text)]
        cut = next((c for c in cuts if 0 < c < len(ws)), len(ws) // 2)
        left, right = ws[:cut] or ws[: len(ws) // 2], ws[cut:] or ws[len(ws) // 2:]
        return {"left": storyboard.compress(left, 3) or "Antes", "right": storyboard.compress(right, 4) or "Depois",
                "t_right": right[0]["s"] if right else start}
    if kind == "negation":
        m = NEG_RX.search(text)
        cut = len(text[:m.start()].split()) if m else 0
        return {"strike": storyboard.compress(ws[cut:], 4) or storyboard.compress(ws, 4),
                "t": ws[cut]["s"] if cut < len(ws) else start}
    if kind == "keyword":
        nums = storyboard.numbers_in(ws)
        label = nums[0]["label"] if nums else (storyboard.keyword(ws) or "")
        return {"value": label}
    return {}


def local_plan(words: list[dict[str, Any]], duration: float, intensity: str, theme: dict[str, Any],
               title: str, fmt: dict[str, int]) -> dict[str, Any]:
    scenes = []
    for n, (a, b) in enumerate(chunks(words)):
        ws = words[a:b]
        text = " ".join(w["w"] for w in ws)
        kind, reason = classify(text, n)
        if intensity == "sutil" and kind in ("compare", "keyword") and n % 2:
            kind, reason = "image", "intensidade sutil"
        kw = storyboard.keyword(ws) or (storyboard.compress(ws, 2))
        start = ws[0]["s"] if n else 0.0
        scenes.append({"id": f"s{n + 1}", "type": kind, "start": round(start, 3), "end": round(ws[-1]["e"], 3),
                       "text": text, "keyword": kw, "data": _data_for(kind, ws, text, start),
                       "zoom": "light" if kind in ("hook", "image") else "punch" if kind == "keyword" else "none",
                       "sfx": [], "enabled": True, "reason": reason})
    for a, b in zip(scenes, scenes[1:]):   # sem buracos entre cenas
        a["end"] = b["start"]
    if scenes:
        scenes[-1]["end"] = round(max(scenes[-1]["end"], duration), 3)
    return {"version": 1, "source": "script", "duration": round(duration, 3), "fps": 30, "format": fmt,
            "intensity": intensity, "title": title, "theme": theme, "scenes": scenes}


def plan(words: list[dict[str, Any]], duration: float, intensity: str, theme: dict[str, Any], title: str,
         fmt: dict[str, int]) -> dict[str, Any]:
    """Timeline do roteiro. Diretor de Edicao se disponivel, senao regras locais."""
    intensity = intensity if intensity in INTENSITIES else "equilibrada"
    sp = _director()
    if sp is not None:
        try:
            try:
                tl = sp.plan(words, duration, intensity, theme=theme, title=title, mode="script",
                             fmt=(fmt["w"], fmt["h"]))
            except TypeError:  # versao sem o parametro fmt
                tl = sp.plan(words, duration, intensity, theme=theme, title=title, mode="script")
            if isinstance(tl, dict) and tl.get("scenes"):
                tl.setdefault("format", fmt)
                return tl
        except Exception as e:  # noqa: BLE001 - nunca derruba: cai nas regras locais
            log.warning("scene_planner falhou, usando regras locais: %s", e)
    return local_plan(words, duration, intensity, theme, title, fmt)


def finish_scene(sc: dict[str, Any], words: list[dict[str, Any]], n: int) -> dict[str, Any]:
    """Campos que o Texto para Video precisa em toda cena (imagem, Ken Burns, transicao, busca)."""
    ws = [w for w in words if sc["start"] - 0.01 <= w["s"] < sc["end"] - 0.01] or words[:1]
    data = sc.setdefault("data", {})
    kw = sc.get("keyword") or data.get("keyword") or storyboard.keyword(ws)
    pt, en = query_for(ws, kw)
    sc["keyword"] = kw
    sc["query"] = data.get("query") or pt
    sc["query_en"] = en
    sc["kenburns"] = data.get("kenburns") or KENBURNS[n % len(KENBURNS)]
    sc.setdefault("transition", "auto")
    sc.setdefault("image", data.get("image"))
    sc.setdefault("enabled", True)
    return sc
