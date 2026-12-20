"""Diretor de Edicao automatico (scene_planner).

Depois que o Whisper (ou o edge-tts, no Texto para Video) entrega as palavras com tempo, este modulo le o
texto e a energia da fala e devolve uma linha do tempo de CENAS variadas (timeline.json). O renderizador
(Remotion para os graficos + FFmpeg para zoom/SFX) so executa a timeline, vestindo cada cena com as cores
e fontes do tema escolhido na galeria (core/theme.py).

Regras (PT-BR, locais, sem API paga):
- Gancho (0 a 4 s): titulo/pilula no topo + zoom leve + whoosh.
- Enumeracao ("primeiro", "segundo", "3 coisas", "passo 1"): lista/checklist marcando item por item no
  segundo exato em que e falado + pop.
- Comparacao ("vs", "melhor que", "antes/depois", "enquanto", "em vez de"): card de comparacao (2 lados).
- Negacao / quebra de objecao ("nao faca", "esqueca", "pare de", "nunca", "sem X"): texto com risco animado
  + som de caneta.
- Termo-chave / conceito / numero: icone neon ou card flutuante (ou B-roll sugerido) + punch-in.
- O resto fica limpo (so a legenda dinamica), para nao poluir.

A intensidade (sutil / equilibrada / dinamica) controla quantas cenas entram e a forca do zoom/SFX.
Contrato completo (schema e exemplos) em docs/TIMELINE.md.
"""
from __future__ import annotations

import copy
import re
from typing import Any, Iterable, Sequence

from . import storyboard
from . import theme as theme_mod
from ..modules.autoedit import broll

VERSION = 1
SCENE_TYPES = ("hook", "list", "compare", "negation", "keyword", "image", "clean")
ZOOMS = ("none", "light", "punch")
INTENSITIES = ("sutil", "equilibrada", "dinamica")
TYPE_NAMES = {"hook": "Gancho", "list": "Lista / checklist", "compare": "Comparação", "negation": "Risco (negação)",
              "keyword": "Termo-chave", "image": "Imagem (B-roll)", "clean": "Câmera limpa"}

# quanto o Diretor "mexe" no video em cada intensidade
INTENSITY: dict[str, dict[str, Any]] = {
    "sutil": {"gap": 4.0, "per_min": 5, "kw_score": 5.0, "zoom_k": 0.6, "sfx": 0.30,
              "types": {"hook", "list", "compare", "negation", "keyword"}, "broll": False, "max_keyword": 2},
    "equilibrada": {"gap": 0.8, "per_min": 10, "kw_score": 3.5, "zoom_k": 1.0, "sfx": 0.42,
                    "types": {"hook", "list", "compare", "negation", "keyword"}, "broll": False, "max_keyword": 99},
    "dinamica": {"gap": 0.5, "per_min": 18, "kw_score": 2.0, "zoom_k": 1.3, "sfx": 0.52,
                 "types": {"hook", "list", "compare", "negation", "keyword"}, "broll": True, "max_keyword": 99},
}
PRIORITY = {"hook": 100, "list": 90, "compare": 80, "negation": 70, "keyword": 50, "image": 10, "clean": 0}

ICON_OF_TOPIC = storyboard.TOPIC_ICON
KENBURNS = ("in", "right", "out", "left")

LIST_NOUNS = ("coisa", "dica", "passo", "erro", "forma", "maneira", "motivo", "razao", "regra", "segredo", "habito",
              "jeito", "estrategia", "etapa", "ferramenta", "pilar", "licao", "sinal", "truque", "ponto")
ORD = storyboard.ORDINALS
COUNT_WORDS = {"dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
               "nove": 9, "dez": 10}
# (frase normalizada, peso) - comparacao
COMPARE_MARKS = ["vs", "versus", "melhor que", "melhor do que", "pior que", "pior do que", "enquanto", "em vez de",
                 "ao inves de", "comparado", "diferenca entre", "contra", "antes", "depois"]
NEG_MARKS = ["nao faca", "nao faz", "nao fala", "nao compre", "nao use", "nao caia", "nao cometa", "nao seja",
             "nunca", "esqueca", "esquece", "pare de", "para de fazer", "chega de", "nada de", "evite", "jamais",
             "nao e sobre", "nao precisa", "e mentira", "mito", "sem"]


# ------------------------------------------------------------------ utilidades

def _n(w: str) -> str:
    return broll._tok(w)


def _clean(w: str) -> str:
    return w.strip(" ,.!?:;\"'…")


def _r(x: float) -> float:
    return round(float(x), 2)


def _span(words: Sequence[dict[str, Any]], a: float, b: float) -> list[dict[str, Any]]:
    return [w for w in words if w["s"] >= a - 0.05 and w["s"] < b]


def _text(ws: Iterable[dict[str, Any]], limit: int = 240) -> str:
    return " ".join(_clean(w["w"]) for w in ws if _clean(w["w"]))[:limit]


def _find(toks: list[str], phrase: str) -> list[int]:
    """Posicoes (indice da 1a palavra) onde a frase normalizada aparece."""
    parts = phrase.split()
    k = len(parts)
    return [i for i in range(len(toks) - k + 1) if toks[i:i + k] == parts]


def _phrase_bounds(words: list[dict[str, Any]], i: int, phrases: list[list[int]]) -> tuple[int, int]:
    for p in phrases:
        if p[0] <= i <= p[-1]:
            return p[0], p[-1]
    return i, i


def _energy_at(energy: tuple[Sequence[float], float, float] | None, t: float) -> float:
    """Energia normalizada (0..1) da fala no segundo t. energy = (valores, hop_s, offset_s)."""
    if not energy:
        return 0.5
    vals, hop, off = energy
    if not len(vals):
        return 0.5
    k = int((t + off) / max(hop, 1e-3))
    lo, hi = max(0, k - 2), min(len(vals), k + 3)
    if lo >= hi:
        return 0.5
    win = max(vals[lo:hi])
    top = max(vals) or 1.0
    return float(min(1.0, win / top))


def _sfx(theme: dict[str, Any] | None, moment: str, t: float, vol: float) -> dict[str, Any]:
    name, mult = theme_mod.sound(theme, moment)
    return {"t": _r(max(0.0, t)), "sound": name, "vol": round(min(1.0, vol * mult), 3)}


def _scene(kind: str, start: float, end: float, words: list[dict[str, Any]], data: dict[str, Any], *,
           keyword: str = "", zoom: str = "none", sfx: list[dict[str, Any]] | None = None,
           reason: str = "", focus: float | None = None) -> dict[str, Any]:
    return {"id": "", "type": kind, "start": _r(start), "end": _r(end), "text": _text(_span(words, start, end)),
            "keyword": keyword, "data": data, "zoom": zoom, "focus": _r(focus if focus is not None else start),
            "sfx": sfx or [], "enabled": True, "reason": reason}


# ------------------------------------------------------------------ construtores (tambem usados ao trocar o tipo)

def build_hook(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None, cfg: dict[str, Any],
               title: str = "") -> dict[str, Any]:
    ws = _span(words, start, end) or words[:12]
    text = title or storyboard.hook(words) or storyboard.compress(ws, 7)
    kicker = storyboard.keyword(ws) if ws else ""
    serif = 2 if len(text.split()) >= 4 else 1
    return _scene("hook", start, end, words, {"title": text, "kicker": kicker[:18], "serif_words": serif},
                  keyword=kicker, zoom="light", sfx=[_sfx(theme, "hook", start + 0.05, cfg["sfx"] + 0.06)],
                  reason="Gancho: primeiros segundos")


def build_list(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None, cfg: dict[str, Any],
               items: list[dict[str, Any]] | None = None, style: str = "numbered", heading: str = "") -> dict[str, Any]:
    ws = _span(words, start, end)
    if not items:
        items = storyboard.extract_list(ws, 3) if len(ws) >= 4 else []
        items = [it for it in items if it.get("t") is not None and start - 0.2 <= it["t"] <= end]
        if len(items) < 2 and ws:   # trecho curto: quebra em 2-3 partes pela fala
            k = max(1, len(ws) // 3)
            items = [{"text": storyboard.compress(ws[i:i + k], 4), "t": ws[i]["s"]} for i in range(0, len(ws), k)][:3]
    items = [{"text": str(it["text"])[:34], "t": _r(it["t"])} for it in items if it.get("text")]
    sfx = [_sfx(theme, "item", it["t"], cfg["sfx"]) for it in items]
    return _scene("list", start, end, words, {"style": style, "heading": heading[:28], "items": items},
                  keyword=heading, zoom="none", sfx=sfx, reason="Enumeração na fala",
                  focus=items[0]["t"] if items else start)


def _side(ws: list[dict[str, Any]], t: float) -> dict[str, Any]:
    """Um lado da comparacao a partir das palavras ditas ('video curto' / '200 seguidores')."""
    nums = storyboard.numbers_in(ws)
    label = storyboard.compress(ws[-4:] if len(ws) > 4 else ws, 3) or "—"
    out: dict[str, Any] = {"label": label[:22], "stat": "", "sub": "", "t": _r(t)}
    if nums:
        out["stat"], sub = storyboard.short_stat(nums[0]["label"])
        out["sub"] = (sub or nums[0]["unit"])[:14]
        out["count_at"] = _r(nums[0]["t"])
    return out


def build_compare(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None,
                  cfg: dict[str, Any], marker: tuple[int, int, str] | None = None) -> dict[str, Any]:
    """marker = (indice da palavra, tamanho, frase) quando a comparacao e explicita ('X melhor que Y')."""
    ws = _span(words, start, end)
    if marker and marker[2] not in ("antes",):
        i, k, m = marker
        left = [w for w in words[:i] if w["s"] >= start - 0.05]
        right = [w for w in words[i + k:] if w["s"] < end]
        cut = next((j for j, w in enumerate(right) if re.search(r"[.!?;]$", w["w"])), None)
        right = right[:cut + 1] if cut is not None else right
        if m.startswith(("em vez", "ao inves")):   # "em vez de X, faca Y": X e o lado ruim
            sep = next((j for j, w in enumerate(right) if re.search(r"[,;:]$", w["w"])), None)
            if sep is not None and sep + 1 < len(right):
                left, right = right[:sep + 1], right[sep + 1:]
        if left and right:
            if m.startswith("melhor"):          # "X melhor que Y": Y perde (esquerda), X ganha (direita)
                left, right = right, left
            a, b = _side(left, left[0]["s"]), _side(right, max(right[0]["s"], left[0]["s"] + 0.8))
            if m.startswith("melhor"):
                a["t"], b["t"] = _r(min(a["t"], b["t"])), _r(max(a["t"], b["t"]))
            sfx = [_sfx(theme, "compare", a["t"], cfg["sfx"]), _sfx(theme, "compare_win", b["t"], cfg["sfx"])]
            return _scene("compare", start, end, words, {"left": a, "right": b, "vs": "VS"}, keyword=b["label"],
                          sfx=sfx, reason="Comparação na fala", focus=b["t"])
    if len(ws) < 4:
        ws = _span(words, start - 1.5, end + 1.5) or ws
    if len(ws) < 2:
        data = {"left": {"label": "Antes", "stat": "", "sub": "", "t": _r(start)},
                "right": {"label": "Depois", "stat": "", "sub": "", "t": _r((start + end) / 2)}}
        return _scene("compare", start, end, words, data, zoom="none", reason="Comparação")
    c = storyboard.compare(ws, end - start)
    sides = {}
    for k in ("left", "right"):
        s = c[k]
        sides[k] = {"label": s["label"], "stat": str(s.get("stat") or "")[:14], "sub": str(s.get("sub") or "")[:14],
                    "t": _r(max(start, s.get("at", start)))}
        if s.get("count_at"):
            sides[k]["count_at"] = _r(s["count_at"])
    if sides["right"]["t"] <= sides["left"]["t"] + 0.6:
        sides["right"]["t"] = _r(min(end - 0.5, sides["left"]["t"] + max(0.8, (end - start) / 2)))
    win = "money" if "R$" in sides["right"]["stat"] else "compare_win"
    sfx = [_sfx(theme, "compare", sides["left"]["t"], cfg["sfx"]), _sfx(theme, win, sides["right"]["t"], cfg["sfx"])]
    return _scene("compare", start, end, words, sides, keyword=sides["right"]["stat"], zoom="none", sfx=sfx,
                  reason="Comparação na fala", focus=sides["right"]["t"])


def build_negation(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None,
                   cfg: dict[str, Any], marker_at: int | None = None, marker_len: int = 1) -> dict[str, Any]:
    ws = _span(words, start, end)
    if marker_at is None:   # trocado pelo usuario: acha a negacao no trecho, senao risca a palavra mais forte
        toks = [_n(w["w"]) for w in ws]
        hit = next(((p, len(m.split())) for m in NEG_MARKS for p in _find(toks, m)), None)
        local, marker_len = hit if hit else (0, 0)
    else:
        local = next((k for k, w in enumerate(ws) if w is words[marker_at]), 0)
    head = ws[local:local + marker_len]
    obj = [w for w in ws[local + marker_len:local + marker_len + 6]]
    strike_ws: list[dict[str, Any]] = []
    for w in obj:
        if _n(w["w"]) in storyboard.STOP and not strike_ws:
            continue
        strike_ws.append(w)
        if len(strike_ws) >= 3 or re.search(r"[.,!?;:]$", w["w"]):
            break
    while strike_ws and _n(strike_ws[-1]["w"]) in storyboard.STOP:
        strike_ws.pop()
    if not strike_ws:
        kw = storyboard.keyword(ws) or (_clean(ws[-1]["w"]) if ws else "")
        strike_ws = [w for w in ws if _clean(w["w"]).upper() == kw.upper()][:1] or ws[-1:]
    lead = " ".join(_clean(w["w"]) for w in head)
    strike = " ".join(_clean(w["w"]) for w in strike_ws)
    t_strike = strike_ws[0]["s"] if strike_ws else start
    data = {"lead": storyboard._cap(lead) if lead else "", "strike": strike[:30], "t": _r(t_strike + 0.15)}
    return _scene("negation", start, end, words, data, keyword=strike, zoom="punch",
                  sfx=[_sfx(theme, "strike", t_strike + 0.15, cfg["sfx"] + 0.05)], reason="Quebra de objeção",
                  focus=t_strike)


def build_keyword(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None,
                  cfg: dict[str, Any], label: str = "", topic: str | None = None, t: float | None = None,
                  broll_on: bool = False, lib: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    ws = _span(words, start, end)
    if not label:
        found = broll.match_topics(ws, list(range(len(ws)))) if ws else []
        if found:
            f = max(found, key=lambda f: broll.TOPICS.get(f["topic"], {"prio": 5})["prio"])
            label, topic, t = f["label"], f["topic"], ws[f["i"]]["s"]
        else:
            label = storyboard.keyword(ws) or (_clean(ws[0]["w"]).upper() if ws else "")
    t = start if t is None else t
    is_num = bool(re.search(r"\d", label))
    kind = "number" if is_num else "concept"
    stat, sub = storyboard.short_stat(label) if is_num else (label, "")
    icon = ICON_OF_TOPIC.get(topic or "", "money" if "R$" in label else "star" if is_num else "bolt")
    data: dict[str, Any] = {"label": stat[:18], "sub": sub[:14], "kind": kind, "icon": icon, "topic": topic or ""}
    en = broll.TOPICS.get(topic or "", {}).get("en", "")
    if en or not is_num:
        data["broll"] = {"query": en or label.lower(), "image": None}
        if broll_on and lib and topic:
            hit = broll.find_local({"topic": topic, "word": label}, lib, set())
            if hit and not hit["video"]:
                data["broll"]["path"] = str(hit["path"])   # vira imagem embutida no render (for_render)
    moment = "money" if "R$" in label else "number" if is_num else "keyword"
    return _scene("keyword", start, end, words, data, keyword=label, zoom="punch",
                  sfx=[_sfx(theme, moment, t, cfg["sfx"])], reason="Número em destaque" if is_num else "Termo-chave",
                  focus=t)


def build_image(words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None,
                cfg: dict[str, Any], n: int = 0) -> dict[str, Any]:
    ws = _span(words, start, end)
    found = broll.match_topics(ws, list(range(len(ws)))) if ws else []
    topic = max(found, key=lambda f: broll.TOPICS.get(f["topic"], {"prio": 5})["prio"])["topic"] if found else None
    kw = storyboard.keyword(ws) if ws else ""
    en = broll.TOPICS.get(topic or "", {}).get("en", "")
    data = {"keyword": kw, "topic": topic or "", "query": en or kw.lower(), "image": None,
            "kenburns": KENBURNS[n % len(KENBURNS)], "caption": storyboard.compress(ws, 6)}
    return _scene("image", start, end, words, data, keyword=kw, zoom="none",
                  sfx=[_sfx(theme, "image", start, cfg["sfx"] * 0.6)] if n else [], reason="Cena do roteiro")


def build(kind: str, words: list[dict[str, Any]], start: float, end: float, theme: dict[str, Any] | None = None,
          intensity: str = "equilibrada", title: str = "") -> dict[str, Any]:
    """Monta uma cena do tipo pedido para o trecho [start, end] (usado quando o usuario troca o tipo)."""
    cfg = INTENSITY.get(intensity, INTENSITY["equilibrada"])
    if kind == "hook":
        return build_hook(words, start, end, theme, cfg, title)
    if kind == "list":
        return build_list(words, start, end, theme, cfg, style="checklist")
    if kind == "compare":
        return build_compare(words, start, end, theme, cfg)
    if kind == "negation":
        return build_negation(words, start, end, theme, cfg)
    if kind == "keyword":
        return build_keyword(words, start, end, theme, cfg)
    if kind == "image":
        return build_image(words, start, end, theme, cfg)
    return _scene("clean", start, end, words, {}, reason="Câmera limpa")


# ------------------------------------------------------------------ deteccao

def _item_end(words: list[dict[str, Any]], t: float, duration: float) -> float:
    """Fim do ultimo item: fim da frase dele (+0.8 s), entre 1.8 e 3.5 s depois de comecar."""
    end = t + 1.8
    for w in words:
        if w["s"] < t:
            continue
        end = w["e"]
        if re.search(r"[.!?;]$", w["w"]) or w["e"] - t >= 3.5:
            break
    return min(duration, max(t + 1.8, min(end + 0.4, t + 3.5)))


def _detect_lists(words: list[dict[str, Any]], toks: list[str], theme, cfg, duration: float) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    # a) marcadores ordinais: primeiro..., segundo..., "passo 1", "dica dois", "numero tres"
    marks: list[tuple[int, int]] = []   # (indice da palavra, tamanho do marcador)
    for i, t in enumerate(toks):
        if t in ORD and not (i + 1 < len(toks) and toks[i + 1] in ("lugar", "vez", "momento", "dia", "ano")):
            marks.append((i, 1))
        elif t in ("passo", "dica", "numero", "erro", "regra", "item") and i + 1 < len(toks) and (
                toks[i + 1].isdigit() or toks[i + 1] in ("um", "uma", "dois", "duas", "tres", "quatro", "cinco")):
            marks.append((i, 2))
    groups: list[list[tuple[int, int]]] = []
    for m in marks:
        if groups and words[m[0]]["s"] - words[groups[-1][-1][0]]["s"] <= 25:
            groups[-1].append(m)
        else:
            groups.append([m])
    for g in groups:
        if len(g) < 2:
            continue
        items = []
        for i, ln in g:
            span = []
            j = i + ln
            while j < len(words) and len(span) < 6:
                span.append(words[j])
                if re.search(r"[.!?,;:]$", words[j]["w"]):
                    break
                j += 1
            txt = storyboard.compress(span, 4)
            if txt:
                items.append({"text": txt, "t": words[i]["s"]})
        if len(items) >= 2:
            start = max(0.0, items[0]["t"] - 0.4)
            end = _item_end(words, items[-1]["t"], duration)
            sc = build_list(words, start, end, theme, cfg, items[:5], "numbered")
            sc["score"] = 10 + len(items)       # marcadores explicitos ganham das listas por virgula
            out.append(sc)
    # b) "3 coisas", "tres dicas", "cinco erros": anuncio + itens por virgula/frases logo depois
    for i, t in enumerate(toks[:-1]):
        n = COUNT_WORDS.get(t) or (int(t) if t.isdigit() and 2 <= int(t) <= 10 else 0)
        if not n or not any(toks[i + 1].startswith(x) for x in LIST_NOUNS):
            continue
        t0 = words[i]["s"]
        if any(s["start"] - 1 <= t0 <= s["end"] for s in out):
            continue
        # itens logo depois do anuncio, ate o 1o ordinal (esse caso a regra (a) ja cobre) ou ~9 s
        stop = next((words[k]["s"] for k, _ in marks if words[k]["s"] > t0), duration)
        win = _span(words, t0 + 0.2, min(duration, t0 + 9, stop - 0.1))
        if stop - t0 < 2.5:     # "3 dicas: primeiro..." -> a lista ordinal ganha o titulo do anuncio
            for sc in out:
                if sc["start"] - 3 <= stop <= sc["end"] and not sc["data"].get("heading"):
                    sc["data"]["heading"] = f"{n} {_clean(words[i + 1]['w'])}".upper()[:28]
                    sc["start"] = _r(max(0.0, t0 - 0.2))
            continue
        items = storyboard.extract_list(win, min(n, 5)) if len(win) >= 4 else []
        items = [it for it in items if it.get("t") is not None][:min(n, 5)]
        if len(items) >= 2:
            heading = f"{n} {_clean(words[i + 1]['w'])}".upper()
            end = _item_end(words, items[-1]["t"], duration)
            sc = build_list(words, max(0.0, t0 - 0.2), end, theme, cfg, items, "checklist", heading)
            sc["score"] = len(items)
            out.append(sc)
    return out


def _detect_compare(words, toks, phrases, theme, cfg, duration) -> list[dict[str, Any]]:
    out = []
    for m in COMPARE_MARKS:
        for p in _find(toks, m):
            if m == "contra" and not (p > 0 and toks[p - 1] in ("x", "vs", "versus")):
                continue
            a, b = _phrase_bounds(words, p, phrases)
            start, end = words[a]["s"], words[b]["e"]
            if m == "antes":   # "antes ... depois/hoje/agora" dentro de ~10 s
                nxt = next((k for k in range(p + 1, len(toks)) if toks[k] in ("depois", "hoje", "agora")
                            and words[k]["s"] - words[p]["s"] <= 10), None)
                if nxt is None:
                    continue
                _, b2 = _phrase_bounds(words, nxt, phrases)
                end = words[b2]["e"]
            elif m == "depois":
                continue      # so conta junto com "antes"
            elif end - start < 3.0 and b + 1 < len(words):   # pega a frase seguinte (o outro lado)
                _, b2 = _phrase_bounds(words, b + 1, phrases)
                end = words[b2]["e"]
            start, end = max(0.0, start - 0.05), min(duration, end + 0.3, start + 8.0)
            if end - start >= 2.2:
                sc = build_compare(words, start, end, theme, cfg, (p, len(m.split()), m))
                sc["reason"] = f"Comparação (\"{m}\")"
                out.append(sc)
    return out


def _detect_negation(words, toks, theme, cfg, duration, allow_sem: bool) -> list[dict[str, Any]]:
    out = []
    for m in NEG_MARKS:
        if m == "sem" and not allow_sem:
            continue
        for p in _find(toks, m):
            k = len(m.split())
            if m == "sem":   # "sem X" so no inicio de frase/apos virgula e com palavra de conteudo depois
                prev_end = p == 0 or re.search(r"[.,!?;:]$", words[p - 1]["w"])
                if not prev_end or p + 1 >= len(toks) or toks[p + 1] in storyboard.STOP:
                    continue
            if p + k >= len(words):
                continue
            start = max(0.0, words[p]["s"] - 0.2)
            end = min(duration, words[min(len(words) - 1, p + k + 4)]["e"] + 1.0, start + 3.6)
            if end - start < 1.4:
                continue
            sc = build_negation(words, start, end, theme, cfg, p, k)
            sc["reason"] = f"Quebra de objeção (\"{m}\")"
            out.append(sc)
    return out


def _detect_keywords(words, phrases, theme, cfg, duration, energy, broll_on: bool) -> list[dict[str, Any]]:
    out = []
    lib = broll.library() if broll_on else None
    for p in phrases:
        found = broll.match_topics(words, p)
        for f in found:
            if f["topic"] == "cta":
                continue
            t = words[f["i"]]["s"]
            prio = broll.TOPICS.get(f["topic"], {"prio": 5})["prio"]
            num = f["topic"] == "numero"
            emph = bool(re.search(r"[!?]$", words[f["i"]]["w"])) or bool(words[f["i"]].get("emph"))
            score = prio * 0.6 + (2.0 if num else 0) + (1.0 if emph else 0) + 2.0 * _energy_at(energy, t)
            start = max(0.0, t - 0.15)
            end = min(duration, t + 2.0)
            sc = build_keyword(words, start, end, theme, cfg, f["label"], f["topic"], t, broll_on, lib)
            sc["score"] = round(score, 2)
            out.append(sc)
    return out


# ------------------------------------------------------------------ planejamento

def _segments(words: list[dict[str, Any]], duration: float, lo: float = 3.0, hi: float = 6.0) -> list[tuple[float, float]]:
    """Cenas de 3 a 6 s cortando em fim de frase (modo roteiro)."""
    if not words:
        return [(0.0, duration)] if duration > 0 else []
    cuts = [0.0]
    for i, w in enumerate(words[:-1]):
        since = w["e"] - cuts[-1]
        nxt = words[i + 1]["s"]
        strong = bool(re.search(r"[.!?…]$", w["w"]))
        soft = bool(re.search(r"[,;:]$", w["w"])) or nxt - w["e"] > 0.35
        if since >= hi or (since >= lo and strong) or (since >= lo + 1.0 and soft):
            cuts.append(round((w["e"] + nxt) / 2, 2))
    if duration - cuts[-1] < lo * 0.6 and len(cuts) > 1:
        cuts.pop()
    cuts.append(duration)
    return [(cuts[i], cuts[i + 1]) for i in range(len(cuts) - 1)]


def _g(t: dict[str, Any], gap: float) -> float:
    return min(gap, 0.15) if t["type"] == "hook" else gap     # logo depois do gancho pode entrar outra cena


def _overlaps(sc: dict[str, Any], taken: list[dict[str, Any]], gap: float) -> bool:
    return any(sc["start"] < t["end"] + _g(t, gap) and t["start"] < sc["end"] + _g(t, gap) for t in taken)


def _trim(sc: dict[str, Any], taken: list[dict[str, Any]], gap: float) -> bool:
    """Encosta a cena nas vizinhas ja aceitas quando a sobra e pequena (mantem >= 70% e >= 2 s)."""
    s, e = sc["start"], sc["end"]
    for t in taken:
        g = _g(t, gap)
        if s < t["end"] + g and t["start"] < e + g:
            if t["start"] <= s:
                s = t["end"] + g
            else:
                e = t["start"] - g
    d = sc["data"]
    keys = [float(sc.get("focus", sc["start"]))] + [float(i["t"]) for i in d.get("items") or []]
    if isinstance(d.get("right"), dict):        # o lado esquerdo pode entrar um pouco depois; o direito nao
        keys.append(float(d["right"]["t"]))
    if s > min(keys) + 0.05 or e < max(keys) + 0.8:     # nao corta o momento-chave da cena
        return False
    keep = e - s
    if keep < max(1.2 if sc["type"] == "keyword" else 2.0, 0.55 * (sc["end"] - sc["start"])) or _overlaps({**sc, "start": s, "end": e}, taken, gap - 0.01):
        return False
    sc["start"], sc["end"] = _r(s), _r(e)
    for k in ("focus",):
        sc[k] = _r(min(max(sc.get(k, s), s), e))
    for side in ("left", "right"):
        if isinstance(sc["data"].get(side), dict):
            sc["data"][side]["t"] = _r(min(max(sc["data"][side]["t"], s), e - 0.3))
    return True


def plan(words: list[dict[str, Any]], duration: float, intensity: str = "equilibrada", *,
         theme: dict[str, Any] | None = None, title: str = "", mode: str = "video",
         energy: tuple[Sequence[float], float, float] | None = None, fmt: tuple[int, int] = (1080, 1920)) -> dict[str, Any]:
    """Palavras com tempo -> timeline.json (dict). Ver docs/TIMELINE.md.

    words: [{w, s, e}] com tempos relativos ao inicio do video/corte.
    mode: "video" (cortes, auto-editor: so cenas pontuais, resto limpo) ou "script" (Texto para Video:
          cobre o video todo com cenas de 3-6 s; trechos sem efeito viram "image" para receber uma figura).
    energy: (valores RMS, hop em s, offset em s) para preferir os momentos de fala mais forte.
    """
    intensity = intensity if intensity in INTENSITIES else "equilibrada"
    cfg = INTENSITY[intensity]
    words = [w for w in words if w.get("w") and w.get("e", 0) > w.get("s", 0) - 1e-6 and w["s"] < duration]
    th = theme or theme_mod.from_template(None)
    tl: dict[str, Any] = {"version": VERSION, "source": mode if mode in ("video", "script") else "video",
                          "duration": _r(duration), "fps": 30, "format": {"w": int(fmt[0]), "h": int(fmt[1])},
                          "intensity": intensity, "title": title, "theme": th, "scenes": []}
    if duration <= 0.5:
        return tl
    toks = [_n(w["w"]) for w in words]
    phrases = broll.phrases(words, max_words=16, gap=0.6) if words else []

    cands: list[dict[str, Any]] = []
    if words:
        cands += _detect_lists(words, toks, th, cfg, duration)
        cands += _detect_compare(words, toks, phrases, th, cfg, duration)
        cands += _detect_negation(words, toks, th, cfg, duration, allow_sem=intensity != "sutil")
    if words and duration >= 3:
        first_end = next((words[p[-1]]["e"] for p in phrases if words[p[-1]]["e"] >= 2.0), 3.5)
        hook_end = min(4.0, max(2.5, first_end + 0.3), duration)
        # uma lista/comparacao que comeca cedo encurta o gancho (minimo 1.5 s) em vez de sumir
        early = [c["start"] for c in cands if c["start"] < hook_end]
        if early:
            hook_end = max(1.5, min(early) - 0.15)
        cands.insert(0, build_hook(words, 0.0, hook_end, th, cfg, title))
        kws = [k for k in _detect_keywords(words, phrases, th, cfg, duration, energy, cfg["broll"])
               if k.get("score", 0) >= cfg["kw_score"]]
        cands += sorted(kws, key=lambda k: -k.get("score", 0))

    limit = 1 + max(1, round(cfg["per_min"] * duration / 60))
    taken: list[dict[str, Any]] = []
    n_kw = 0
    for sc in sorted(cands, key=lambda s: (-PRIORITY[s["type"]], -s.get("score", 0), s["start"])):
        if sc["type"] not in cfg["types"] and sc["type"] != "hook":
            continue
        gap = 0.3 if sc["type"] == "hook" else cfg["gap"]
        if len(taken) >= limit:
            break
        if _overlaps(sc, taken, gap) and not _trim(sc, taken, gap):
            continue
        if sc["type"] == "keyword":
            if n_kw >= cfg["max_keyword"]:
                continue
            n_kw += 1
        taken.append(sc)

    if tl["source"] == "script":   # cobre os buracos com cenas de imagem de 3-6 s
        filled = []
        n = 0
        for a, b in _segments(words, duration):
            free = [(a, b)]
            for t in taken:
                free = [part for (x, y) in free for part in ((x, min(y, t["start"])), (max(x, t["end"]), y)) if part[1] - part[0] > 0.05]
            for x, y in free:
                if y - x >= 1.2:
                    filled.append(build_image(words, x, y, th, cfg, n))
                    n += 1
        taken += filled

    for sc in taken:
        sc.pop("score", None)
        if sc["zoom"] == "punch" and cfg["zoom_k"] < 0.8:
            sc["zoom"] = "light"
    taken.sort(key=lambda s: s["start"])
    if tl["source"] == "script":   # roteiro: sem buracos entre cenas (o vazio estica a cena anterior)
        for a, b in zip(taken, taken[1:]):
            if 0 < b["start"] - a["end"] < 1.2:
                a["end"] = b["start"]
        if taken and taken[0]["start"] > 0:
            taken[0]["start"] = 0.0
        if taken and duration - taken[-1]["end"] < 1.2:
            taken[-1]["end"] = _r(duration)
    for i, sc in enumerate(taken, 1):
        sc["id"] = f"s{i}"
    tl["scenes"] = taken
    return tl


# ------------------------------------------------------------------ validacao, edicao e saida para o render

def validate(tl: dict[str, Any]) -> dict[str, Any]:
    """Corrige uma timeline vinda de fora (UI, outra thread, arquivo): tipos, tempos, zoom e SFX."""
    out = copy.deepcopy(tl) if isinstance(tl, dict) else {}
    dur = float(out.get("duration") or 0)
    out["version"] = VERSION
    out.setdefault("source", "video")
    out.setdefault("fps", 30)
    out.setdefault("format", {"w": 1080, "h": 1920})
    if out.get("intensity") not in INTENSITIES:
        out["intensity"] = "equilibrada"
    if not isinstance(out.get("theme"), dict):
        out["theme"] = theme_mod.from_template(None)
    scenes = []
    for i, sc in enumerate(out.get("scenes") or []):
        if not isinstance(sc, dict) or sc.get("type") not in SCENE_TYPES:
            continue
        s = max(0.0, float(sc.get("start") or 0))
        e = float(sc.get("end") or s)
        if dur:
            s, e = min(s, dur), min(e, dur)
        if e - s < 0.3:
            continue
        sc = {**sc, "start": _r(s), "end": _r(e)}
        sc["id"] = str(sc.get("id") or f"s{i + 1}")
        sc["zoom"] = sc.get("zoom") if sc.get("zoom") in ZOOMS else "none"
        sc["enabled"] = bool(sc.get("enabled", True))
        sc["data"] = sc.get("data") if isinstance(sc.get("data"), dict) else {}
        sc["sfx"] = [x for x in (sc.get("sfx") or []) if isinstance(x, dict) and isinstance(x.get("sound"), str)
                     and isinstance(x.get("t"), (int, float))]
        sc.setdefault("text", "")
        sc.setdefault("keyword", "")
        sc.setdefault("focus", sc["start"])
        sc.setdefault("reason", "")
        scenes.append(sc)
    out["scenes"] = sorted(scenes, key=lambda x: x["start"])
    return out


def apply_edits(tl: dict[str, Any], edits: list[dict[str, Any]], words: list[dict[str, Any]]) -> dict[str, Any]:
    """Aplica a lista de cenas editada na interface (remover = enabled false; trocar o tipo refaz o conteudo).

    edits: [{id, type?, enabled?, start?, end?, data?}]. Cenas novas (id que nao existe) tambem entram.
    """
    by_id = {s["id"]: s for s in tl.get("scenes") or []}
    out = copy.deepcopy(tl)
    scenes = []
    seen = set()
    for ed in edits or []:
        if not isinstance(ed, dict):
            continue
        base = by_id.get(str(ed.get("id")))
        kind = ed.get("type") if ed.get("type") in SCENE_TYPES else (base or {}).get("type")
        if not kind:
            continue
        start = float(ed.get("start", (base or {}).get("start", 0)))
        end = float(ed.get("end", (base or {}).get("end", start + 2)))
        if base is None or abs(base["start"] - start) > 0.05 or abs(base["end"] - end) > 0.05:
            # o plano pode ter mudado (energia, texto): procura a mesma cena pelo tempo
            base = next((s for s in tl.get("scenes") or [] if s["type"] == kind and abs(s["start"] - start) <= 0.05
                         and abs(s["end"] - end) <= 0.05), base)
        retime = base is not None and (abs(start - base["start"]) > 0.05 or abs(end - base["end"]) > 0.05)
        if base is None or kind != base["type"] or retime:
            sc = build(kind, words, start, end, tl.get("theme"), tl.get("intensity", "equilibrada"), tl.get("title", ""))
            sc["reason"] = "Editado por você"
        else:
            sc = copy.deepcopy(base)
        if isinstance(ed.get("data"), dict):
            sc["data"] = {**sc["data"], **ed["data"]}
        sc["id"] = str(ed.get("id") or f"u{len(scenes) + 1}")
        sc["enabled"] = bool(ed.get("enabled", True))
        seen.add(sc["id"])
        scenes.append(sc)
    out["scenes"] = scenes
    return validate(out)


def active(tl: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in tl.get("scenes") or [] if s.get("enabled", True) and s.get("type") != "clean"]


def zoom_events(tl: dict[str, Any]) -> list[dict[str, float]]:
    """Cenas -> eventos de zoom no formato de modules/clips/effects.py (rampas suaves, sem tranco)."""
    k = INTENSITY.get(tl.get("intensity", "equilibrada"), INTENSITY["equilibrada"])["zoom_k"]
    dur = float(tl.get("duration") or 0)
    evs = []
    for sc in active(tl):
        if sc["zoom"] == "light":
            s = sc["start"]
            evs.append({"s": s, "e": min(dur, max(sc["end"], s + 1.6)), "z": 0.05 * k, "ramp": 0.5, "rin": 0.6, "rout": 0.6})
        elif sc["zoom"] == "punch":
            s = max(0.0, float(sc.get("focus", sc["start"])) - 0.1)
            evs.append({"s": s, "e": min(dur, max(s + 1.0, min(sc["end"], s + 2.2))), "z": 0.11 * k,
                        "ramp": 0.22, "rin": 0.22, "rout": 0.45})
    from ..modules.clips import effects
    return effects._merge(evs, 0.5)


def sfx_events(tl: dict[str, Any]) -> list[dict[str, Any]]:
    """SFX de todas as cenas ativas, sem dois sons colados (>= 0.3 s)."""
    dur = float(tl.get("duration") or 0)
    evs = sorted((e for sc in active(tl) for e in sc.get("sfx") or [] if 0 <= e["t"] < max(0.1, dur - 0.2)),
                 key=lambda e: (e["t"], -float(e.get("vol", 0.4))))
    out: list[dict[str, Any]] = []
    for e in evs:
        if not out or e["t"] - out[-1]["t"] >= 0.3:
            out.append({"t": float(e["t"]), "sound": e["sound"], "vol": float(e.get("vol", 0.4))})
    return out


def for_render(tl: dict[str, Any]) -> dict[str, Any]:
    """Versao enxuta da timeline que vai para o Remotion (so cenas ativas, sem texto longo)."""
    slim = {k: tl[k] for k in ("version", "source", "duration", "fps", "format", "intensity", "title", "theme") if k in tl}
    slim["scenes"] = [{k: v for k, v in s.items() if k not in ("text", "reason")} for s in active(tl)]
    for s in slim["scenes"]:
        b = s.get("data", {}).get("broll")
        if isinstance(b, dict) and b.get("path"):
            b["image"] = b.get("image") or _inline_image(b.pop("path"))
            b.pop("path", None)
    return slim


def _inline_image(path: str) -> str | None:
    """Foto local (assets/broll) vira data: URL para o Chrome do Remotion abrir sem servidor."""
    import base64
    from pathlib import Path

    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    p = Path(path)
    try:
        if p.suffix.lower() in mime and p.is_file() and p.stat().st_size < 3_000_000:
            return f"data:{mime[p.suffix.lower()]};base64," + base64.b64encode(p.read_bytes()).decode()
    except OSError:
        return None
    return None


def summary(tl: dict[str, Any]) -> list[dict[str, Any]]:
    """Lista curta para a interface: tempo, tipo e o que aparece."""
    out = []
    for s in tl.get("scenes") or []:
        d = s.get("data") or {}
        what = {
            "hook": d.get("title"),
            "list": " · ".join(i["text"] for i in d.get("items") or []),
            "compare": f"{d.get('left', {}).get('label', '')} vs {d.get('right', {}).get('label', '')}",
            "negation": f"{d.get('lead', '')} (riscado: {d.get('strike', '')})".strip(),
            "keyword": f"{d.get('label', '')} {d.get('sub', '')}".strip(),
            "image": d.get("keyword") or d.get("query"),
            "clean": "",
        }.get(s["type"], "")
        out.append({"id": s["id"], "type": s["type"], "name": TYPE_NAMES[s["type"]], "start": s["start"],
                    "end": s["end"], "what": what or "", "enabled": s.get("enabled", True), "reason": s.get("reason", "")})
    return out
