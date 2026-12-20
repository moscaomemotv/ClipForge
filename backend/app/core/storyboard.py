"""Roteiro pela fala: entende o corte e adapta o conteudo do template escolhido a historia do video.

Fluxo: transcricao (faster-whisper) -> frases -> interpretacao (comparacao antes/depois, lista de passos,
numeros, temas, gancho) -> roteiro com tempos -> conteudo de cada camada do template:

- splitCompare: rotulos, numeros/palavras-chave e os 2 "prints" gerados a partir do que e dito,
  cada lado entrando no segundo em que e falado;
- numberedList: itens tirados da fala (enumeracoes, "primeiro/segundo", virgulas) no tempo exato;
- neonTitle: gancho do corte; neonIcons: icones dos temas falados; lineChart: rotulos/meta;
- scriptCard: linhas reais do roteiro acendendo conforme a fala;
- efeitos sonoros nos momentos do roteiro (entrada dos itens, numeros, gancho).

Interpretacao local por regras (PT-BR). Se o Ollama estiver rodando no PC (gratis, local), um modelo
pequeno refina o roteiro; sem ele, as regras resolvem.
"""
from __future__ import annotations

import json
import re
import textwrap
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .. import config
from ..modules.autoedit import broll

STOP = set("""a o e as os um uma uns umas de do da dos das no na nos nas em por para pra pro com sem que se ser
foi era sao tem ter ja nao sim mais menos muito muita isso esse essa este esta aqui ali la eu tu ele ela nos voce
voces vc eles elas meu minha seu sua como quando onde porque pq mas ou entao tipo assim ai ne gente coisa vai vou
fazer faz feito ate tambem so bem bom boa agora hoje vamos olha cara mano ta tava estou esta sobre isso aquilo
lo la me te lhe ao aos pelo pela pelos pelas num numa porque cada qual quem tudo nada todo toda todos todas""".split())
FILLER_START = {"entao", "tipo", "olha", "gente", "e", "ai", "bom", "bem", "mano", "cara", "assim", "ne", "pessoal",
                "galera", "ok", "beleza", "sim", "nao", "mas", "que", "porque"}

LEFT_MARK = ["a maioria", "todo mundo", "o comum", "o errado", "do jeito errado", "antes", "eu fazia", "eu fiz",
             "o que nao funciona", "em vez de", "ao inves de", "o que eu fazia", "o tradicional", "normalmente",
             "muita gente", "a galera"]
RIGHT_MARK = ["mas", "porem", "so que", "o certo", "agora", "hoje", "depois", "com o metodo", "o que funciona",
              "a diferenca", "o segredo", "na verdade", "foi quando", "entao eu", "ate que", "quando eu comecei"]
ORDINALS = {"primeiro": 1, "primeira": 1, "segundo": 2, "segunda": 2, "terceiro": 3, "terceira": 3, "quarto": 4,
            "quarta": 4, "quinto": 5, "quinta": 5}

TOPIC_ICON = {"dinheiro": "money", "numero": "money", "oferta": "money", "crescimento": "rocket", "solucao": "bolt",
              "problema": "eye", "cliente": "target", "sucesso": "star", "garantia": "check", "aprender": "brain",
              "tempo": "cycle", "digital": "bolt", "negocio": "target", "cta": "arrow", "urgencia": "bolt",
              "presente": "star"}


def _n(w: str) -> str:
    return broll._tok(w)


def _clean(w: str) -> str:
    return w.strip(" ,.!?:;\"'…")


def _cap(s: str) -> str:
    s = s.strip()
    return s[:1].upper() + s[1:] if s else s


def _strip_filler(ws: list[dict[str, Any]]) -> list[dict[str, Any]]:
    i = 0
    while i < len(ws) - 1 and _n(ws[i]["w"]) in FILLER_START:
        i += 1
    return ws[i:]


def compress(ws: list[dict[str, Any]], max_words: int = 5) -> str:
    """Frase curta e legivel a partir de um trecho falado (sem muletas no inicio, sem pontuacao no fim)."""
    ws = _strip_filler(ws)
    out = [_clean(w["w"]) for w in ws[:max_words]]
    while out and _n(out[-1]) in STOP:     # nao terminar em "de", "que", "o"...
        out.pop()
    return _cap(" ".join(x for x in out if x))


def keyword(ws: list[dict[str, Any]]) -> str:
    """Palavra mais forte do trecho (tema falado, senao a palavra de conteudo mais longa)."""
    found = broll.match_topics(ws, list(range(len(ws)))) if ws else []
    for f in sorted(found, key=lambda f: -broll.TOPICS[f["topic"]]["prio"]):
        first = _n(f["label"].split()[0]) if f["label"] else ""
        if f["topic"] != "numero" and len(f["label"]) <= 12 and first not in STOP and first not in ("mes", "dia"):
            return f["label"]
    cands = [_clean(w["w"]) for w in ws if _n(w["w"]) not in STOP and len(_n(w["w"])) > 3]
    return max(cands, key=len).upper() if cands else ""


NUM_WORDS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
             "oito": 8, "nove": 9, "dez": 10, "quinze": 15, "vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50,
             "cem": 100, "duzentos": 200, "quinhentos": 500, "mil": 1000}
UNIT_OK = re.compile(r"^(client|venda|view|visualiza|seguidor|inscrit|real|reais|dia|hora|minut|mes|meses|semana|quilo|kg|kilo|"
                     r"grama|litro|km|metro|ano|livro|pagina|"
                     r"lead|pedido|contrato|aluno|pessoa|video|post|curtida|like|vez|vezes|porcent|mil|k$)")


def numbers_in(ws: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Numeros ditos com o que eles contam: 'R$ 97', '30 clientes', 'um cliente', '487 mil views'."""
    out = []
    for i in range(len(ws)):
        lab = broll._number_label(ws, i)
        t = _n(ws[i]["w"])
        nxt = _n(ws[i + 1]["w"]) if i + 1 < len(ws) else ""
        nxt2 = _n(ws[i + 2]["w"]) if i + 2 < len(ws) else ""
        if not lab:
            num = None
            if re.fullmatch(r"\d+([.,]\d+)?", t) and not re.fullmatch(r"(19|20)\d\d", t):
                num = ws[i]["w"].strip(" ,.!?:;")
            elif t in NUM_WORDS and t != "mil" and UNIT_OK.match(nxt or "-"):
                num = str(NUM_WORDS[t])
            if num is None or not UNIT_OK.match(nxt or "-"):
                continue
            lab = num
            if nxt == "mil":
                lab += " MIL"
                nxt, nxt2 = nxt2, ""
        unit = nxt if UNIT_OK.match(nxt or "-") and nxt not in ("mil", "reais", "porcento") else ""
        if lab.endswith("%") or "REAIS" in lab:
            unit = ""
        out.append({"label": lab, "t": ws[i]["s"], "unit": _clean(ws[min(i + 1, len(ws) - 1)]["w"]).lower() if unit else ""})
    return out


def _value(label: str) -> float:
    m = re.search(r"[\d.,]+", label)
    if not m:
        return 0.0
    raw = m.group(0).rstrip(".,")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", raw) or "," in raw:   # 10.000 / 1,5
        raw = raw.replace(".", "").replace(",", ".")
    try:
        v = float(raw)
    except ValueError:
        return 0.0
    up = label.upper()
    return v * (1e6 if "MILH" in up else 1e3 if "MIL" in up or up.endswith("K") else 1)


def short_stat(label: str) -> tuple[str, str]:
    """'10 MIL REAIS' -> ('10K', 'reais'); 'R$ 97' -> ('R$ 97', '')."""
    up = label.upper()
    sub = ""
    for unit in (" REAIS", " DIAS", " HORAS", " MIN"):
        if up.endswith(unit):
            up, sub = up[: -len(unit)], unit.strip().lower()
    up = up.replace(" MILHÕES", "M").replace(" MILHÃO", "M").replace(" MIL", "K")
    return up.strip(), sub


# ------------------------------------------------------------------ lista

def extract_list(words: list[dict[str, Any]], count: int = 3) -> list[dict[str, Any]]:
    """Itens {text, t} na ordem da fala."""
    toks = [_n(w["w"]) for w in words]
    # 1) marcadores: primeiro/segundo..., "passo 1", "numero um"
    items: list[dict[str, Any]] = []
    for i, t in enumerate(toks):
        is_ord = t in ORDINALS or (t in ("passo", "dica", "numero", "erro") and i + 1 < len(toks)
                                    and (toks[i + 1].isdigit() or toks[i + 1] in ("um", "dois", "tres", "quatro")))
        if not is_ord:
            continue
        j = i + (2 if t in ("passo", "dica", "numero", "erro") else 1)
        span = []
        while j < len(words) and len(span) < 6:
            span.append(words[j])
            if re.search(r"[.!?,;:]$", words[j]["w"]):
                break
            j += 1
        txt = compress(span, 4)
        if txt:
            items.append({"text": txt, "t": words[i]["s"]})
    if len(items) >= 2:
        return items[:max(count, 4)]
    # 2) enumeracao por virgulas: "pedi indicacao, procurar no google, mandar mensagem e esperar"
    best: list[dict[str, Any]] = []
    for idx in broll.phrases(words, max_words=40, gap=0.9):
        clauses, cur = [], []
        for i in idx:
            cur.append(words[i])
            if words[i]["w"].endswith(":"):       # "faço assim: a, b e c" -> a lista comeca depois dos dois pontos
                clauses, cur = [], []
            elif re.search(r"[,;]$", words[i]["w"]):
                clauses.append(cur)
                cur = []
        if cur:
            # "... e esperar": o ultimo item costuma vir depois de um "e"
            k = next((p for p in range(len(cur) - 1, 0, -1) if _n(cur[p]["w"]) == "e"), None)
            if clauses and k is not None and len(cur) - k <= 5:
                clauses += [cur[:k], cur[k + 1:]] if k > 0 else [cur[k + 1:]]
            else:
                clauses.append(cur)
        clauses = [c for c in clauses if c]
        short = [c for c in clauses if len(c) <= 6]
        if len(short) >= 3 and len(short) >= len(clauses) - 1 and len(short) > len(best):
            best = [{"text": compress(c, 4), "t": c[0]["s"]} for c in short]
    best = [b for b in best if b["text"]]
    if len(best) >= 3:
        return best[:max(count, 4)]
    # 3) uma ideia por frase (as que tem tema primeiro), em ordem
    sent = [s for s in broll.phrases(words, max_words=18, gap=0.6) if len(s) >= 3]
    scored = []
    for s in sent:
        ws = [words[i] for i in s]
        found = broll.match_topics(words, s)
        score = max((broll.TOPICS[f["topic"]]["prio"] for f in found), default=0)
        anchor = min((f["i"] for f in found), default=s[0])
        k = s.index(anchor) if anchor in s else 0
        span = ws[max(0, k - 1): max(0, k - 1) + 5] if found else ws
        scored.append({"text": compress(span, 4), "t": ws[0]["s"], "score": score})
    pick = sorted(sorted(scored, key=lambda x: -x["score"])[:count], key=lambda x: x["t"])
    return [{"text": p["text"], "t": p["t"]} for p in pick if p["text"]]


# ------------------------------------------------------------------ comparacao

def _find_mark(text_toks: list[str], marks: list[str], start: int = 0) -> int | None:
    joined = " " + " ".join(text_toks) + " "
    best = None
    for m in marks:
        pos = joined.find(" " + m + " ", len(" ".join(text_toks[:start])) if start else 0)
        if pos >= 0:
            k = joined[:pos].count(" ")
            if k >= start and (best is None or k < best):
                best = k
    return best


def compare(words: list[dict[str, Any]], duration: float) -> dict[str, Any]:
    """Divide a fala em lado A (jeito comum / problema / antes) e lado B (metodo / solucao / depois)."""
    toks = [_n(w["w"]) for w in words]
    n = len(words)
    left_at = _find_mark(toks, LEFT_MARK)
    pivot = _find_mark(toks, RIGHT_MARK, start=max(3, (left_at or 0) + 3))
    if pivot is None or pivot < 3 or pivot > n - 3:
        # sem virada explicita: problema na 1a metade, solucao na 2a (narrativa mais comum de marketing)
        pivot = n // 2
        for k in range(n // 3, 2 * n // 3):
            if re.search(r"[.!?]$", words[k - 1]["w"]):
                pivot = k
                break
    a, b = words[:pivot], words[pivot:]
    joined = " ".join(toks)
    if re.search(r"\bantes\b", joined) and re.search(r"\b(depois|hoje|agora)\b", joined):
        labels = ("Antes", "Depois")
    elif re.search(r"\berrad", joined) or re.search(r"\bcerto\b", joined):
        labels = ("Jeito errado", "Jeito certo")
    elif any(f["topic"] == "problema" for f in broll.match_topics(a, list(range(len(a))))):
        labels = ("O problema", "A solução")
    elif re.search(r"\b(maioria|todo mundo|muita gente)\b", joined):
        labels = ("A maioria", "Quem faz certo")
    else:
        labels = ("Jeito comum", "Com o método")
    na, nb = numbers_in(a), numbers_in(b)
    sides = []
    for i, (ws, nums) in enumerate(((a, na), (b, nb))):
        side: dict[str, Any] = {"label": labels[i], "at": round(max(0.2, ws[0]["s"] - 0.1), 2) if ws else 0.2,
                                "text": " ".join(_clean(w["w"]) for w in ws)[:400], "words": ws}
        if nums:
            pickn = max(nums, key=lambda x: _value(x["label"])) if i else min(nums, key=lambda x: _value(x["label"]))
            side["stat"], sub = short_stat(pickn["label"])
            side["sub"] = sub or pickn["unit"]
            side["count_at"] = round(pickn["t"], 2)
        else:
            side["stat"], side["sub"] = keyword(ws) or labels[i].split()[-1].upper(), ""
        sides.append(side)
    # se so um lado tem numero, o outro mostra a palavra-chave (nunca inventa numero)
    return {"left": sides[0], "right": sides[1], "pivot_t": b[0]["s"] if b else duration / 2}


# ------------------------------------------------------------------ gancho, roteiro, icones

def hook(words: list[dict[str, Any]], max_words: int = 7) -> str:
    sents = broll.phrases(words, max_words=22, gap=0.7)
    first = [s for s in sents if words[s[0]]["s"] < max(6.0, (words[-1]["e"] if words else 0) * 0.45)]
    best, score = None, -1.0
    for s in first or sents:
        txt = " ".join(words[i]["w"] for i in s)
        sc = (2 if "?" in txt else 0) + max((broll.TOPICS[f["topic"]]["prio"] for f in broll.match_topics(words, s)),
                                            default=0) * 0.5 - words[s[0]]["s"] * 0.05
        if sc > score:
            best, score = s, sc
    return compress([words[i] for i in best], max_words) if best else ""


def script_lines(words: list[dict[str, Any]], n: int = 8) -> list[dict[str, Any]]:
    sents = [s for s in broll.phrases(words, max_words=12, gap=0.55) if s]
    lines = [{"text": compress([words[i] for i in s], 6), "t": words[s[0]]["s"]} for s in sents]
    lines = [x for x in lines if x["text"]]
    if len(lines) > n:   # mantem a historia inteira: amostra espalhada
        step = len(lines) / n
        lines = [lines[int(i * step)] for i in range(n)]
    return lines


def icons_timeline(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out, last = [], -9.0
    for s in broll.phrases(words):
        for f in broll.match_topics(words, s):
            ic = TOPIC_ICON.get(f["topic"])
            t = words[f["i"]]["s"]
            if ic and t - last >= 1.8 and (not out or out[-1]["icon"] != ic):
                out.append({"icon": ic, "t": round(t, 2)})
                last = t
                break
    return out


# ------------------------------------------------------------------ "prints" gerados

def render_print(side: dict[str, Any], topic: str | None, accent: str, out: Path, good: bool,
                 photo: Path | None = None, items: list[str] | None = None) -> Path:
    """Print no estilo do template (bloco de imagem + linhas), com o que e dito naquele lado."""
    W, H = 600, 720
    img = Image.new("RGB", (W, H), (14, 17, 28))
    d = ImageDraw.Draw(img)
    col = broll._hex(accent)
    grey = (120, 132, 150)
    # bloco de imagem no topo: foto da biblioteca/internet ou icone do tema
    box = (28, 28, W - 28, 300)
    if photo:
        try:
            with Image.open(photo) as ph:
                ph = ImageOps.fit(ImageOps.exif_transpose(ph).convert("RGB"), (box[2] - box[0], box[3] - box[1]))
                if not good:
                    ph = ImageOps.grayscale(ph).convert("RGB")
                mask = Image.new("L", ph.size, 0)
                ImageDraw.Draw(mask).rounded_rectangle([0, 0, ph.size[0] - 1, ph.size[1] - 1], 22, fill=255)
                img.paste(ph, box[:2], mask)
        except OSError:
            photo = None
    if not photo:
        d.rounded_rectangle(box, 22, fill=(24, 28, 44))
        glow = Image.new("RGB", (W, H), (0, 0, 0))
        cx, cy, r = W // 2, (box[1] + box[3]) // 2, 92
        ImageDraw.Draw(glow).ellipse([cx - r * 1.4, cy - r * 1.4, cx + r * 1.4, cy + r * 1.4], fill=col if good else grey)
        img = Image.blend(img, Image.composite(glow.filter(ImageFilter.GaussianBlur(40)), img,
                                               glow.convert("L").point(lambda v: 255 if v else 0)), 0.35)
        d = ImageDraw.Draw(img)
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col if good else grey)
        icon = broll.TOPICS.get(topic or "", {}).get("icon", "check" if good else "warning")
        if not good and topic not in ("problema",):
            icon = "warning"
        broll.draw_icon(d, "shield" if good and icon == "check" else icon, cx, cy, int(r * 0.78))
    # linhas: itens (x / check) ou a fala resumida
    y = 330
    f_item = broll._font("Montserrat-Bold.ttf", 34)
    rows = [x for x in (items or []) if x][:5]
    if not rows:
        rows = textwrap.wrap(side.get("text", ""), 26)[:5]
        bullets = False
    else:
        bullets = True
    for row in rows:
        if bullets:
            if good:
                d.line([(40, y + 20), (52, y + 32), (72, y + 8)], fill=col, width=6)
            else:
                d.line([(42, y + 8), (66, y + 32)], fill=grey, width=6)
                d.line([(66, y + 8), (42, y + 32)], fill=grey, width=6)
            x0 = 92
        else:
            x0 = 40
        txt = row if len(row) <= 24 else row[:23] + "…"
        d.text((x0, y), txt, font=f_item, fill=(235, 240, 248) if good else (170, 178, 192))
        y += 70
    # barras "skeleton" restantes, acesas no lado bom (mantem o visual do template)
    while y < H - 60:
        wd = [0.85, 0.65, 0.75, 0.5][(y // 70) % 4]
        d.rounded_rectangle([40, y + 8, 40 + int((W - 80) * wd), y + 30], 11, fill=col if good else (48, 54, 70))
        y += 64
    img.save(out, quality=92)
    return out


# ------------------------------------------------------------------ LLM local opcional

def _llm(text: str) -> dict[str, Any] | None:
    """Ollama local (gratis). Devolve {title, left:{label,stat,sub}, right:{...}, list:[...]} ou None."""
    if not config.LLM_ENABLED:
        return None
    import httpx

    try:
        if httpx.get(f"{config.LLM_URL}/api/tags", timeout=1.0).status_code != 200:
            return None
        prompt = (
            "Você é editor de vídeos curtos de marketing. Leia a fala abaixo (português) e devolva SÓ um JSON com: "
            '"title" (gancho de até 7 palavras), "left" e "right" (comparação: lado comum/problema/antes e '
            'lado do método/solução/depois, cada um com "label" até 3 palavras, "stat" número curto como 1.2K '
            'ou uma palavra forte se não houver número dito, "sub" unidade curta ou vazio), e "list" (3 itens de '
            "até 4 palavras, usando as palavras ditas, na ordem da fala). Não invente números que não foram ditos.\n\n"
            f"FALA: {text[:3000]}")
        r = httpx.post(f"{config.LLM_URL}/api/generate", timeout=config.LLM_TIMEOUT,
                       json={"model": config.LLM_MODEL, "prompt": prompt, "format": "json", "stream": False,
                             "options": {"temperature": 0.2}})
        data = json.loads(r.json().get("response", "{}"))
        return data if isinstance(data, dict) else None
    except Exception:  # noqa: BLE001 - sem Ollama = regras
        return None


def _time_of(text: str, words: list[dict[str, Any]], after: float = 0.0) -> float | None:
    keys = [_n(k) for k in text.split() if len(_n(k)) >= 4]
    for w in words:
        if w["s"] < after:
            continue
        t = _n(w["w"])
        if any(t == k or (len(t) >= 5 and (k.startswith(t) or t.startswith(k))) for k in keys):
            return w["s"]
    return None


# ------------------------------------------------------------------ montagem final

def build(words: list[dict[str, Any]], duration: float, layers: list[dict[str, Any]], user: dict[str, Any] | None,
          out_dir: Path, prefix: str, online: bool = False) -> dict[str, Any]:
    """Conteudo do template adaptado a fala + roteiro (para mostrar na tela) + efeitos sonoros."""
    from . import media

    user = user or {}
    types = {l.get("type") for l in layers}
    content: dict[str, Any] = {}
    story: dict[str, Any] = {"beats": []}
    sfx_ev: list[dict[str, Any]] = []
    if not words:
        return {"content": user, "story": story, "sfx": []}
    llm = _llm(" ".join(w["w"] for w in words)) if types & {"splitCompare", "numberedList", "neonTitle"} else None
    story["interpreter"] = f"ollama:{config.LLM_MODEL}" if llm else "regras"

    title = (llm or {}).get("title") or hook(words)
    content["title"] = user.get("title") or title
    story["title"] = content["title"]

    if "numberedList" in types:
        lay = next(l for l in layers if l.get("type") == "numberedList")
        count = int(lay.get("count") or 3)
        items = extract_list(words, count)
        if llm and isinstance(llm.get("list"), list) and len(llm["list"]) >= 2:
            last = 0.0
            items = []
            for it in llm["list"][:4]:
                t = _time_of(str(it), words, last)
                items.append({"text": _cap(str(it))[:30], "t": t if t is not None else None})
                last = (t or last) + 0.2
        ulist = [x for x in (user.get("list") or []) if x]
        if ulist:
            content["list"] = ulist
        else:
            content["list"] = [i["text"] for i in items]
            content["listTimes"] = [i["t"] for i in items]
            for i in items:
                if i.get("t") is not None:
                    sfx_ev.append({"t": i["t"], "sound": "pop", "vol": 0.45})
        story["list"] = content["list"]

    cmp_: dict[str, Any] | None = None
    if "splitCompare" in types or "lineChart" in types:
        cmp_ = compare(words, duration)
        if llm:
            for side in ("left", "right"):
                for k in ("label", "stat", "sub"):
                    v = (llm.get(side) or {}).get(k)
                    if isinstance(v, str) and v.strip() and len(v) <= 24:
                        cmp_[side][k] = v.strip()
        story["compare"] = {s: {k: cmp_[s].get(k) for k in ("label", "stat", "sub", "at")} for s in ("left", "right")}

    if "splitCompare" in types and cmp_:
        lay = next(l for l in layers if l.get("type") == "splitCompare")
        accent = (lay.get("items") or [{}, {"color": "#22D3EE"}])[-1].get("color") or "#22D3EE"
        ustats = user.get("stats") or []
        list_items = content.get("list") if "numberedList" in types else None
        stats = []
        items_used = 0
        lib = broll.library()
        for i, side in enumerate((cmp_["left"], cmp_["right"])):
            u = ustats[i] if i < len(ustats) and isinstance(ustats[i], dict) else {}
            ws = side["words"]
            found = broll.match_topics(ws, list(range(len(ws)))) if ws else []
            topic = max(found, key=lambda f: broll.TOPICS[f["topic"]]["prio"])["topic"] if found else None
            photo = None
            if topic and topic not in ("numero", "cta"):
                ev = {"topic": topic, "word": next((f["label"] for f in found if f["topic"] == topic), "")}
                hit = broll.find_local(ev, lib, set()) if lib else None
                if hit and not hit["video"]:
                    photo = hit["path"]
                elif online and broll.TOPICS[topic]["en"]:
                    got = broll.fetch_online(broll.TOPICS[topic]["en"], False, i)
                    photo = got["path"] if got and not got["video"] else None
            # itens falados que pertencem a este lado viram as linhas do print
            side_items = []
            if list_items and content.get("listTimes"):
                lo = side["words"][0]["s"] if ws else 0
                hi = side["words"][-1]["e"] if ws else duration
                side_items = [it for it, t in zip(list_items, content["listTimes"]) if t is not None and lo <= t <= hi]
                items_used += len(side_items)
            if not side_items:
                side_items = [x["text"] for x in extract_list(ws, 3)] if len(ws) >= 6 else []
            img = None
            if not u.get("image"):
                p = render_print(side, topic, accent if i else "#94A3B8", out_dir / f"{prefix}_print{i + 1}.jpg",
                                 good=bool(i), photo=photo, items=side_items)
                img = media.file_url(p)
            stats.append({"label": u.get("label") or side["label"], "stat": u.get("stat") or side["stat"],
                          "sub": u.get("sub") if u.get("sub") is not None else side.get("sub", ""),
                          "image": u.get("image") or img, "at": side["at"],
                          **({"countAt": side["count_at"]} if side.get("count_at") and not u.get("stat") else {})})
            sfx_ev.append({"t": side["at"], "sound": "whoosh" if i == 0 else
                           ("cash" if "R$" in str(stats[-1]["stat"]) else "riser" if re.search(r"\d", str(stats[-1]["stat"])) else "ding"),
                           "vol": 0.5})
        content["stats"] = stats

    if "lineChart" in types and cmp_:
        lay = next(l for l in layers if l.get("type") == "lineChart")
        blocks = [dict(b) for b in (lay.get("blocks") or [])][:2]
        if len(blocks) == 2:
            blocks[0]["label"], blocks[1]["label"] = cmp_["left"]["label"], cmp_["right"]["label"]
            content["chart"] = {"blocks": blocks, "goalLabel": cmp_["right"]["stat"] if re.search(r"\d", cmp_["right"]["stat"]) else "META",
                                "starts": [cmp_["left"]["at"], cmp_["right"]["at"]]}
            sfx_ev.append({"t": cmp_["right"]["at"], "sound": "riser", "vol": 0.45})

    if "scriptCard" in types:
        lay = next(l for l in layers if l.get("type") == "scriptCard")
        lines = script_lines(words, int(lay.get("lines") or 8))
        content["script"] = {"title": (keyword(words) or lay.get("title") or "ROTEIRO").upper()[:18],
                             "lines": [x["text"] for x in lines], "times": [x["t"] for x in lines]}
        story["script"] = content["script"]["lines"]

    if "neonIcons" in types:
        tl = icons_timeline(words)
        if len(tl) >= 2:
            content["icons"] = tl
            sfx_ev += [{"t": x["t"], "sound": "pop", "vol": 0.35} for x in tl]

    if "neonTitle" in types:
        sfx_ev.append({"t": 0.08, "sound": "whoosh", "vol": 0.4})

    # roteiro legivel (o que entra em cada momento)
    beats = [{"t": 0.0, "what": "Gancho", "text": content["title"]}]
    if content.get("stats"):
        beats += [{"t": s["at"], "what": s["label"], "text": f"{s['stat']} {s.get('sub') or ''}".strip()} for s in content["stats"]]
    for i, it in enumerate(content.get("list") or []):
        t = (content.get("listTimes") or [None] * 9)[i]
        beats.append({"t": t, "what": f"Item {i + 1}", "text": it})
    for ic in content.get("icons") or []:
        beats.append({"t": ic["t"], "what": "Ícone", "text": ic["icon"]})
    story["beats"] = sorted([b for b in beats if b["t"] is not None], key=lambda b: b["t"])
    sfx_ev = [e for e in sfx_ev if e.get("t") is not None and 0 <= e["t"] < duration - 0.2]
    dedup: list[dict[str, Any]] = []
    for e in sorted(sfx_ev, key=lambda e: (e["t"], -e["vol"])):
        if not dedup or e["t"] - dedup[-1]["t"] > 0.35:
            dedup.append(e)
    sfx_ev = dedup
    return {"content": content, "story": story, "sfx": sorted(sfx_ev, key=lambda e: e["t"])}
