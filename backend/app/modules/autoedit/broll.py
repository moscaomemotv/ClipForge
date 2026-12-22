"""B-roll pela fala: imagens, motions e efeitos sonoros escolhidos pelo que e dito no video.

Pensado para videos de marketing/vendas, funciona em qualquer video com fala.

1. Le a transcricao (faster-whisper, ja na linha do tempo cortada) e divide em frases.
2. Em cada frase procura temas (dinheiro, crescimento, tempo, urgencia, problema, solucao,
   cliente, celular, oferta, garantia, chamada para acao, numeros/precos...).
3. Para cada tema escolhido monta um evento NO SEGUNDO EXATO da palavra:
   - visual: sua biblioteca (assets/broll, pastas/nomes por tema) -> busca gratis opcional
     (Pexels com chave gratis, ou Openverse sem chave) -> cartao gerado aqui (icone + texto);
   - efeito sonoro combinando com o tema (caixa registradora no dinheiro, relogio no tempo...);
   - motion: punch-in de zoom na enfase ou tremida nos problemas/urgencia.
4. Monta os filtros do FFmpeg: Ken Burns nas fotos, video b-roll em tela cheia ou cartao
   deslizando com fade. Tudo local; a internet so e usada se voce ligar a busca.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

from ... import config
from ...config import FONTS_DIR

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}

DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "density": 0.6,        # 0..1: quantos momentos ganham imagem
    "mode": "auto",        # auto | full (tela cheia) | card (cartao/janela)
    "online": False,       # buscar imagens/videos gratis na internet quando faltar na biblioteca
    "cards": True,         # gerar cartao com icone quando nao houver imagem
    "sfx": True,
    "motion": True,
    "volume": 0.55,
    "visual": True,        # False = so sons e motions, sem imagem na tela
    "ai": False,           # desenhar as figuras com a IA local (core/local_ai.py)
    "avoid_until": 0.0,    # nao cobre o inicio (ex.: titulo animado)
}


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _tok(w: str) -> str:
    return re.sub(r"[^\w$%]", "", norm(w))


# --------------------------------------------------------------------------- temas
# stems: prefixos (sem acento) que disparam o tema; phrases: expressoes de 2+ palavras.
# en: termo de busca em ingles (bancos gratis); sfx: sons por ordem de preferencia.

TOPICS: dict[str, dict[str, Any]] = {
    "cta": {"label": "Chamada para ação", "prio": 6, "icon": "cursor", "color": "#22D3EE", "en": "click button smartphone",
            "stems": ["clique", "clica", "inscrev", "compre", "garanta", "acesse", "baixe", "comenta", "compartilh",
                      "cadastr", "matricul"],
            "phrases": ["link na bio", "link da bio", "saiba mais", "botao abaixo", "aqui embaixo", "ativa o sininho",
                        "deixa o like", "chama no direct", "manda mensagem"],
            "sfx": ["click", "whoosh"], "motion": "punch", "kind": "card"},
    "urgencia": {"label": "Urgência", "prio": 5, "icon": "alarm", "color": "#F43F5E", "en": "countdown timer alarm",
                 "stems": ["urgent", "limitad", "esgot"],
                 "phrases": ["ultimas vagas", "ultimas unidades", "so hoje", "somente hoje", "nao perca", "corre que",
                             "vai acabar", "ultima chance", "por tempo limitado", "acaba hoje", "ate meia noite"],
                 "sfx": ["alarm", "riser"], "motion": "shake", "kind": "card"},
    "numero": {"label": "Número", "prio": 5, "icon": "number", "color": "#FACC15", "en": "",
               "stems": [], "phrases": [], "sfx": ["pop", "ding"], "motion": "punch", "kind": "card"},
    "dinheiro": {"label": "Dinheiro", "prio": 4, "icon": "money", "color": "#22C55E", "en": "money cash",
                 "stems": ["dinheir", "lucr", "fatur", "renda", "reais", "real=", "grana", "salari", "pix", "milion",
                           "rico", "riquez", "economiz", "investi", "receita", "caixa"],
                 "phrases": ["ganhar dinheiro", "mil reais", "por mes"],
                 "sfx": ["cash", "ding"], "motion": "punch", "kind": "broll"},
    "oferta": {"label": "Oferta", "prio": 4, "icon": "tag", "color": "#F97316", "en": "sale discount shopping",
               "stems": ["descont", "promoc", "oferta", "cupom", "gratis", "gratuit", "bonus", "preco", "barat",
                         "black"],
               "phrases": ["de graca", "por cento", "metade do preco"],
               "sfx": ["cash", "pop"], "motion": "punch", "kind": "card"},
    "problema": {"label": "Problema", "prio": 3, "icon": "warning", "color": "#EF4444", "en": "stressed frustrated person",
                 "stems": ["problem", "dificil", "dificuldade", "erro", "errad", "prejuiz", "cansad", "frustr", "travad",
                           "medo", "ansied", "fracass", "perde", "perdi", "dor", "dores", "sofr", "estress", "crise",
                           "divida"],
                 "phrases": ["nao consegue", "nao funciona", "jogando dinheiro fora", "do jeito errado"],
                 "sfx": ["boom", "glitch"], "motion": "shake", "kind": "broll"},
    "solucao": {"label": "Solução", "prio": 3, "icon": "bulb", "color": "#FDE047", "en": "idea lightbulb success",
                "stems": ["soluc", "resolv", "segredo", "metodo", "estrateg", "simples", "facil", "truque", "formula",
                      "sistema", "ferramenta"],
                "phrases": ["passo a passo", "o jeito certo", "a chave", "funciona de verdade"],
                "sfx": ["sparkle", "ding"], "motion": "punch", "kind": "card"},
    "crescimento": {"label": "Crescimento", "prio": 3, "icon": "chart", "color": "#34D399", "en": "business growth chart",
                    "stems": ["cresc", "result", "escal", "aument", "dobr", "tripl", "multiplic", "vend", "subi",
                              "meta", "alavanc", "explod"],
                    "phrases": ["mais vendas", "mais clientes", "de zero a"],
                    "sfx": ["riser", "ding"], "motion": "punch", "kind": "broll"},
    "tempo": {"label": "Tempo", "prio": 2, "icon": "clock", "color": "#60A5FA", "en": "clock time",
              "stems": ["tempo", "minut", "hora", "horas", "prazo", "rapid", "rapidinho", "semana", "agenda", "produtiv"],
              "phrases": ["em poucos dias", "em 30 dias", "em 7 dias", "todo dia", "da noite pro dia"],
              "sfx": ["tick", "whoosh"], "motion": None, "kind": "broll"},
    "garantia": {"label": "Garantia", "prio": 3, "icon": "shield", "color": "#38BDF8", "en": "handshake trust",
                 "stems": ["garantia", "segur", "confian", "comprovad", "testad", "aprovad", "certificad"],
                 "phrases": ["risco zero", "sem risco", "seu dinheiro de volta", "dinheiro de volta"],
                 "sfx": ["ding", "sparkle"], "motion": "punch", "kind": "card"},
    "cliente": {"label": "Clientes", "prio": 2, "icon": "people", "color": "#A78BFA", "en": "happy customers people",
                "stems": ["client", "pessoas", "publico", "seguidor", "audienc", "comunidad", "aluno", "familia",
                          "equipe", "time"],
                "phrases": [], "sfx": ["pop", "whoosh"], "motion": None, "kind": "broll"},
    "digital": {"label": "Digital", "prio": 2, "icon": "phone", "color": "#22D3EE", "en": "smartphone social media",
                "stems": ["celular", "aplicativ", "app", "instagram", "tiktok", "youtube", "whatsapp", "internet",
                          "online", "site", "redes", "digital", "anuncio", "trafego", "email"],
                "phrases": ["redes sociais"], "sfx": ["notify", "pop"], "motion": None, "kind": "broll"},
    "sucesso": {"label": "Sucesso", "prio": 2, "icon": "trophy", "color": "#FBBF24", "en": "success celebration",
                "stems": ["sucesso", "conquist", "vitori", "venc", "sonho", "liberdad", "realiz", "campe", "top"],
                "phrases": ["mudou minha vida", "mudar sua vida"], "sfx": ["ding", "sparkle"], "motion": "punch",
                "kind": "broll"},
    "aprender": {"label": "Aprendizado", "prio": 2, "icon": "book", "color": "#818CF8", "en": "learning study laptop",
                 "stems": ["curso", "aula", "aprend", "ensin", "conhecimento", "treinament", "mentori", "estud",
                           "ebook", "livro"],
                 "phrases": [], "sfx": ["pop", "whoosh"], "motion": None, "kind": "broll"},
    "negocio": {"label": "Negócio", "prio": 2, "icon": "store", "color": "#F472B6", "en": "small business entrepreneur",
                "stems": ["empres", "negoci", "marca", "loja", "produto", "empreend", "servico", "mercado"],
                "phrases": [], "sfx": ["whoosh", "pop"], "motion": None, "kind": "broll"},
    # figura desenhada para o que foi dito, seja qual for o assunto (IA local)
    "figura": {"label": "Figura", "prio": 1, "icon": "number", "color": "#22D3EE", "en": "", "stems": [], "phrases": [],
               "sfx": ["swipe", "pop"], "motion": None, "kind": "broll"},
    "presente": {"label": "Presente", "prio": 3, "icon": "gift", "color": "#E879F9", "en": "gift box",
                 "stems": ["presente", "brinde", "surpresa", "exclusiv"],
                 "phrases": [], "sfx": ["sparkle", "pop"], "motion": "punch", "kind": "card"},
}

NUM_RX = re.compile(r"^(r\$)?\d+([.,]\d+)?(%|k|mil)?$")
NUM_UNITS = {"%": "%", "porcento": "%", "mil": " MIL", "milhao": " MILHÃO", "milhoes": " MILHÕES", "reais": " REAIS",
             "k": "K", "dias": " DIAS", "horas": " HORAS", "minutos": " MIN", "vezes": "X"}


def _number_label(words: list[dict[str, Any]], i: int) -> str | None:
    """'R$ 997', '50%', '10 MIL', '3X' a partir das palavras ao redor."""
    raw = words[i]["w"].strip(" ,.!?:;")
    t = _tok(raw)
    prev = _tok(words[i - 1]["w"]) if i > 0 else ""
    if not NUM_RX.match(t) and not (t.startswith("r$") and NUM_RX.match(t[2:])):
        return None
    if not re.sub(r"[^\d]", "", raw):
        return None
    label = raw.upper().replace("R$", "R$ ").replace("  ", " ").strip()
    if prev == "r$":
        label = "R$ " + label
    nxt = _tok(words[i + 1]["w"]) if i + 1 < len(words) else ""
    nxt2 = _tok(words[i + 2]["w"]) if i + 2 < len(words) else ""
    if nxt == "por" and nxt2 == "cento":
        label += "%"
    elif nxt in NUM_UNITS and not label.endswith("%"):
        label += NUM_UNITS[nxt]
        if nxt in ("mil", "milhao", "milhoes") and nxt2 == "reais" and "R$" not in label:
            label = "R$ " + label
    # numeros soltos ("2 coisas", "2026") so contam com unidade/moeda, ou se forem grandes
    if re.fullmatch(r"\d{1,2}", label) or re.fullmatch(r"(19|20)\d\d", label):
        return None
    return label


def phrases(words: list[dict[str, Any]], max_words: int = 14, gap: float = 0.55) -> list[list[int]]:
    out: list[list[int]] = []
    cur: list[int] = []
    for i, w in enumerate(words):
        if cur and (w["s"] - words[cur[-1]]["e"] > gap or len(cur) >= max_words):
            out.append(cur)
            cur = []
        cur.append(i)
        if re.search(r"[.!?…]$", w["w"].strip()):
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def match_topics(words: list[dict[str, Any]], idx: list[int]) -> list[dict[str, Any]]:
    """Temas encontrados numa frase: [{topic, i (palavra que dispara), label}]."""
    toks = [_tok(words[i]["w"]) for i in idx]
    text = " " + " ".join(toks) + " "
    found: list[dict[str, Any]] = []
    for i in idx:
        lab = _number_label(words, i)
        if lab:
            found.append({"topic": "numero", "i": i, "label": lab})
    for tid, tp in TOPICS.items():
        for ph in tp["phrases"]:
            pos = text.find(" " + ph + " ")
            if pos >= 0:
                k = min(text[:pos].count(" "), len(idx) - 1)
                span = [words[j]["w"].strip(" ,.!?:;") for j in idx[k:k + len(ph.split())]]
                found.append({"topic": tid, "i": idx[k], "label": " ".join(span).upper()})
                break
        else:
            for k, t in enumerate(toks):
                if len(t) < 3:
                    continue
                if any(t == s[:-1] if s.endswith("=") else (t.startswith(s) if len(s) > 3 else t == s)
                       for s in tp["stems"]):
                    found.append({"topic": tid, "i": idx[k], "label": words[idx[k]]["w"].strip(" ,.!?:;").upper()})
                    break
    # dinheiro com numero vira so o numero (cartao com o valor)
    if any(f["topic"] == "numero" for f in found):
        found = [f for f in found if f["topic"] not in ("dinheiro",)]
    return found


def plan(words: list[dict[str, Any]], duration: float, cfg: dict[str, Any],
         items: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Eventos {t, e, topic, label, word, phrase, kind, sfx, motion} na linha do tempo do video final.

    Temas com imagem/video na sua biblioteca ganham preferencia (vale mais um b-roll real que um cartao).
    """
    c = {**DEFAULTS, **(cfg or {})}
    items = library() if items is None else items
    density = max(0.05, min(1.0, float(c["density"])))
    min_gap = 9.0 - 6.0 * density
    start_at = max(0.6, float(c.get("avoid_until") or 0))
    cands: list[dict[str, Any]] = []
    for idx in phrases(words):
        p_end = words[idx[-1]]["e"]
        seen: set[int] = set()
        for f in match_topics(words, idx):
            if f["i"] in seen:          # "em 30 dias" (tempo) e "30 DIAS" (numero) na mesma palavra
                continue
            seen.add(f["i"])
            tp = TOPICS[f["topic"]]
            w = words[f["i"]]
            score = tp["prio"] + (0.5 if re.search(r"R\$|%", f["label"]) else 0.0)
            cand = {"t": max(0.0, w["s"] - 0.08), "phrase_end": p_end, "topic": f["topic"],
                    "label": f["label"][:28], "word": w["w"].strip(" ,.!?:;"),
                    "phrase": " ".join(words[i]["w"] for i in idx)[:160],
                    "kind": tp["kind"], "score": score, "motion": tp["motion"]}
            if items and f["topic"] not in ("cta", "numero") and find_local(cand, items, set()):
                cand["score"] += 1.0
            cands.append(cand)
    # escolhe primeiro os temas mais fortes, respeitando o espaco minimo entre imagens
    events: list[dict[str, Any]] = []
    for ev in sorted(cands, key=lambda x: (-x["score"], x["t"])):
        if ev["t"] < start_at or ev["t"] > duration - 1.0:
            continue
        gap = min_gap * (0.6 if ev["score"] >= 5 else 1.0)
        if any(abs(ev["t"] - o["t"]) < gap for o in events):
            continue
        if any(o["topic"] == ev["topic"] and abs(ev["t"] - o["t"]) < gap * 2.5 for o in events):
            continue
        events.append(ev)
    events.sort(key=lambda x: x["t"])
    for k, ev in enumerate(events):
        lo, hi = (1.4, 2.4) if ev["kind"] == "card" else (1.8, 3.4)
        e = min(max(ev["phrase_end"] + 0.25, ev["t"] + lo), ev["t"] + hi, duration - 0.05)
        if k + 1 < len(events):
            e = min(e, events[k + 1]["t"] - 0.25)
        ev["e"] = round(max(e, ev["t"] + 0.8), 3)
        ev["t"] = round(ev["t"], 3)
        ev.pop("phrase_end", None)
        ev.pop("score", None)
    used: dict[str, int] = {}
    for ev in events:   # alterna os sons do tema para nao repetir sempre o mesmo
        opts = TOPICS[ev["topic"]]["sfx"]
        n = used.get(ev["topic"], 0)
        ev["sfx"] = opts[n % len(opts)] if c.get("sfx", True) and opts else None
        if ev["sfx"] and ev["topic"] == "numero" and "R$" in ev["label"]:
            ev["sfx"] = "cash"
        used[ev["topic"]] = n + 1
        if not c.get("motion", True):
            ev["motion"] = None
    return events


# --------------------------------------------------------------------------- biblioteca local

def library(root: Path | None = None) -> list[dict[str, Any]]:
    root = root or config.BROLL_DIR
    if not root.exists():
        return []
    items = []
    for p in sorted(root.rglob("*")):
        ext = p.suffix.lower()
        if ext not in IMAGE_EXTS | VIDEO_EXTS or not p.is_file():
            continue
        rel = norm(str(p.relative_to(root)).rsplit(".", 1)[0])
        tags = {t for t in re.split(r"[^a-z0-9]+", rel) if len(t) > 1}
        items.append({"path": p, "tags": tags, "video": ext in VIDEO_EXTS})
    return items


def _topic_terms(topic: str) -> set[str]:
    tp = TOPICS.get(topic, {})
    terms = {topic, norm(tp.get("label", "")).split(" ")[0]}
    terms |= {s for s in tp.get("stems", []) if len(s) > 3}
    terms |= set(tp.get("en", "").split())
    return {t for t in terms if t}


def find_local(ev: dict[str, Any], items: list[dict[str, Any]], used: set[str]) -> dict[str, Any] | None:
    word = _tok(ev["word"])
    terms = _topic_terms(ev["topic"])
    best, best_score = None, 0.0
    for it in items:
        score = 0.0
        for tag in it["tags"]:
            if word and len(word) > 3 and (tag == word or tag.startswith(word[:5])):
                score += 3
            if any(tag == t or (len(t) > 3 and tag.startswith(t)) for t in terms):
                score += 1.5
        if score <= 0:
            continue
        score += 0.5 if it["video"] else 0
        score -= 2.5 if str(it["path"]) in used else 0
        if score > best_score:
            best, best_score = it, score
    return best


# --------------------------------------------------------------------------- busca gratis (opcional)

def _cache_name(provider: str, query: str, ext: str) -> Path:
    h = hashlib.sha1(f"{provider}:{query}".encode()).hexdigest()[:16]
    return config.BROLL_CACHE / f"{provider}_{h}{ext}"


def _download(url: str, dst: Path, headers: dict[str, str] | None = None) -> Path | None:
    import httpx

    try:
        with httpx.stream("GET", url, headers=headers, timeout=20, follow_redirects=True) as r:
            r.raise_for_status()
            tmp = dst.with_suffix(dst.suffix + ".part")
            size = 0
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > 60 * 1024 * 1024:
                        raise ValueError("arquivo grande demais")
                    f.write(chunk)
        tmp.replace(dst)
        return dst
    except Exception:  # noqa: BLE001 - sem internet = segue com cartao gerado
        return None


def fetch_online(query: str, vertical: bool, variant: int = 0) -> dict[str, Any] | None:
    """Pexels (videos e fotos, chave gratis em CLIPFORGE_PEXELS_API_KEY) ou Openverse (fotos CC, sem chave)."""
    import httpx

    if not query:
        return None
    config.BROLL_CACHE.mkdir(parents=True, exist_ok=True)
    orient = "portrait" if vertical else "landscape"
    key = config.PEXELS_API_KEY
    q = f"{query}|{orient}|{variant}"
    for ext in (".mp4", ".jpg"):
        hit = _cache_name("pexels" if key else "openverse", q, ext)
        if hit.is_file():
            return {"path": hit, "video": ext == ".mp4", "source": "pexels" if key else "openverse"}
    try:
        if key:
            h = {"Authorization": key}
            r = httpx.get("https://api.pexels.com/videos/search", headers=h, timeout=10,
                          params={"query": query, "orientation": orient, "per_page": 8, "size": "medium"})
            vids = r.json().get("videos", []) if r.status_code == 200 else []
            if vids:
                v = vids[variant % len(vids)]
                files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
                files.sort(key=lambda f: abs(min(f["width"], f["height"]) - 1080))
                if files:
                    p = _download(files[0]["link"], _cache_name("pexels", q, ".mp4"))
                    if p:
                        return {"path": p, "video": True, "source": "pexels"}
            r = httpx.get("https://api.pexels.com/v1/search", headers=h, timeout=10,
                          params={"query": query, "orientation": orient, "per_page": 8})
            photos = r.json().get("photos", []) if r.status_code == 200 else []
            if photos:
                ph = photos[variant % len(photos)]
                p = _download(ph["src"].get("large2x") or ph["src"]["original"], _cache_name("pexels", q, ".jpg"))
                if p:
                    return {"path": p, "video": False, "source": "pexels"}
            return None
        r = httpx.get("https://api.openverse.org/v1/images/", timeout=10,
                      params={"q": query, "license_type": "commercial", "page_size": 10,
                              "aspect_ratio": "tall" if vertical else "wide", "mature": "false"},
                      headers={"User-Agent": "ClipForge/1.0 (local video editor)"})
        res = r.json().get("results", []) if r.status_code == 200 else []
        res = [x for x in res if x.get("url") and (x.get("width") or 0) >= 800]
        if res:
            x = res[variant % len(res)]
            p = _download(x["url"], _cache_name("openverse", q, ".jpg"))
            if p:
                try:
                    with Image.open(p) as im:
                        im.verify()
                except Exception:  # noqa: BLE001
                    p.unlink(missing_ok=True)
                    return None
                return {"path": p, "video": False, "source": "openverse",
                        "credit": f"{x.get('title') or 'imagem'} - {x.get('creator') or '?'} ({x.get('license', '').upper()})"}
    except Exception:  # noqa: BLE001
        return None
    return None


# --------------------------------------------------------------------------- cartoes gerados

def _hex(c: str) -> tuple[int, int, int]:
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(FONTS_DIR / name), size)
    except OSError:
        return ImageFont.load_default(size)


def draw_icon(d: ImageDraw.ImageDraw, kind: str, cx: int, cy: int, r: int, fg=(10, 14, 24)) -> None:
    """Icones simples desenhados (sem depender de fonte de emoji)."""
    lw = max(3, r // 7)
    if kind in ("money", "number"):
        f = _font("Anton-Regular.ttf", int(r * 1.45))
        d.text((cx, cy), "$" if kind == "money" else "#", font=f, fill=fg, anchor="mm")
    elif kind == "tag":
        f = _font("Anton-Regular.ttf", int(r * 1.25))
        d.text((cx, cy), "%", font=f, fill=fg, anchor="mm")
    elif kind == "warning":
        pts = [(cx, cy - r * 0.8), (cx + r * 0.85, cy + r * 0.65), (cx - r * 0.85, cy + r * 0.65)]
        d.polygon(pts, outline=fg, width=lw)
        d.line([(cx, cy - r * 0.3), (cx, cy + r * 0.2)], fill=fg, width=lw)
        d.ellipse([cx - lw * 0.7, cy + r * 0.36, cx + lw * 0.7, cy + r * 0.36 + lw * 1.4], fill=fg)
    elif kind == "chart":
        pts = [(cx - r * 0.75, cy + r * 0.5), (cx - r * 0.25, cy), (cx + r * 0.1, cy + r * 0.25), (cx + r * 0.7, cy - r * 0.5)]
        d.line(pts, fill=fg, width=lw, joint="curve")
        d.polygon([(cx + r * 0.75, cy - r * 0.6), (cx + r * 0.35, cy - r * 0.55), (cx + r * 0.7, cy - r * 0.2)], fill=fg)
        d.line([(cx - r * 0.8, cy + r * 0.7), (cx + r * 0.8, cy + r * 0.7)], fill=fg, width=max(2, lw // 2))
    elif kind in ("clock", "alarm"):
        d.ellipse([cx - r * 0.7, cy - r * 0.62, cx + r * 0.7, cy + r * 0.78], outline=fg, width=lw)
        d.line([(cx, cy + r * 0.08), (cx, cy - r * 0.38)], fill=fg, width=lw)
        d.line([(cx, cy + r * 0.08), (cx + r * 0.32, cy + r * 0.22)], fill=fg, width=lw)
        if kind == "alarm":
            d.arc([cx - r * 0.95, cy - r * 0.95, cx - r * 0.25, cy - r * 0.25], 180, 270, fill=fg, width=lw)
            d.arc([cx + r * 0.25, cy - r * 0.95, cx + r * 0.95, cy - r * 0.25], 270, 360, fill=fg, width=lw)
    elif kind == "bulb":
        d.ellipse([cx - r * 0.55, cy - r * 0.8, cx + r * 0.55, cy + r * 0.3], outline=fg, width=lw)
        d.rectangle([cx - r * 0.28, cy + r * 0.32, cx + r * 0.28, cy + r * 0.62], outline=fg, width=lw)
        d.line([(cx - r * 0.2, cy + r * 0.8), (cx + r * 0.2, cy + r * 0.8)], fill=fg, width=lw)
    elif kind == "shield":
        pts = [(cx, cy - r * 0.8), (cx + r * 0.7, cy - r * 0.5), (cx + r * 0.6, cy + r * 0.3), (cx, cy + r * 0.85),
               (cx - r * 0.6, cy + r * 0.3), (cx - r * 0.7, cy - r * 0.5)]
        d.polygon(pts, outline=fg, width=lw)
        d.line([(cx - r * 0.3, cy), (cx - r * 0.05, cy + r * 0.28), (cx + r * 0.35, cy - r * 0.25)], fill=fg, width=lw)
    elif kind == "people":
        for dx, s in ((-0.38, 0.8), (0.38, 0.8), (0, 1.0)):
            hx = cx + dx * r
            hr = r * 0.22 * s
            d.ellipse([hx - hr, cy - r * 0.45 - hr, hx + hr, cy - r * 0.45 + hr], fill=fg)
            d.pieslice([hx - r * 0.42 * s, cy - r * 0.05, hx + r * 0.42 * s, cy + r * 0.85 * s], 180, 360, fill=fg)
    elif kind == "phone":
        d.rounded_rectangle([cx - r * 0.42, cy - r * 0.8, cx + r * 0.42, cy + r * 0.8], radius=r * 0.15, outline=fg, width=lw)
        d.line([(cx - r * 0.12, cy + r * 0.6), (cx + r * 0.12, cy + r * 0.6)], fill=fg, width=lw)
    elif kind == "trophy":
        d.pieslice([cx - r * 0.55, cy - r * 1.1, cx + r * 0.55, cy + r * 0.3], 0, 180, fill=fg)
        d.rectangle([cx - r * 0.55, cy - r * 0.8, cx + r * 0.55, cy - r * 0.4], fill=fg)
        d.arc([cx - r * 0.85, cy - r * 0.75, cx - r * 0.35, cy - r * 0.05], 90, 270, fill=fg, width=lw)
        d.arc([cx + r * 0.35, cy - r * 0.75, cx + r * 0.85, cy - r * 0.05], 270, 90, fill=fg, width=lw)
        d.rectangle([cx - r * 0.1, cy + r * 0.25, cx + r * 0.1, cy + r * 0.55], fill=fg)
        d.rectangle([cx - r * 0.45, cy + r * 0.55, cx + r * 0.45, cy + r * 0.75], fill=fg)
    elif kind == "book":
        d.polygon([(cx, cy - r * 0.45), (cx - r * 0.8, cy - r * 0.65), (cx - r * 0.8, cy + r * 0.55), (cx, cy + r * 0.75)],
                  outline=fg, width=lw)
        d.polygon([(cx, cy - r * 0.45), (cx + r * 0.8, cy - r * 0.65), (cx + r * 0.8, cy + r * 0.55), (cx, cy + r * 0.75)],
                  outline=fg, width=lw)
    elif kind == "store":
        d.rectangle([cx - r * 0.7, cy - r * 0.15, cx + r * 0.7, cy + r * 0.7], outline=fg, width=lw)
        d.polygon([(cx - r * 0.85, cy - r * 0.15), (cx - r * 0.6, cy - r * 0.7), (cx + r * 0.6, cy - r * 0.7),
                   (cx + r * 0.85, cy - r * 0.15)], fill=fg)
        d.rectangle([cx - r * 0.2, cy + r * 0.2, cx + r * 0.2, cy + r * 0.7], fill=fg)
    elif kind == "gift":
        d.rectangle([cx - r * 0.7, cy - r * 0.2, cx + r * 0.7, cy + r * 0.75], outline=fg, width=lw)
        d.rectangle([cx - r * 0.8, cy - r * 0.45, cx + r * 0.8, cy - r * 0.2], fill=fg)
        d.line([(cx, cy - r * 0.45), (cx, cy + r * 0.75)], fill=fg, width=lw)
        d.ellipse([cx - r * 0.45, cy - r * 0.8, cx - r * 0.02, cy - r * 0.45], outline=fg, width=lw)
        d.ellipse([cx + r * 0.02, cy - r * 0.8, cx + r * 0.45, cy - r * 0.45], outline=fg, width=lw)
    else:  # cursor / seta de clique
        pts = [(cx - r * 0.45, cy - r * 0.75), (cx + r * 0.55, cy + r * 0.1), (cx + r * 0.05, cy + r * 0.2),
               (cx + r * 0.35, cy + r * 0.75), (cx + r * 0.12, cy + r * 0.85), (cx - r * 0.15, cy + r * 0.3),
               (cx - r * 0.45, cy + r * 0.6)]
        d.polygon(pts, fill=fg)


def _fit(text: str, font_file: str, max_w: int, max_h: int) -> ImageFont.FreeTypeFont:
    size = max_h
    while size > 12:
        f = _font(font_file, size)
        l, t, r, b = f.getbbox(text)
        if r - l <= max_w and b - t <= max_h:
            return f
        size = int(size * 0.92)
    return _font(font_file, 12)


def render_card(ev: dict[str, Any], out: Path, ow: int, oh: int) -> tuple[Path, int, int]:
    """Cartao de vidro (estilo HUD) com icone + texto do tema. PNG transparente."""
    tp = TOPICS[ev["topic"]]
    accent = _hex(tp["color"])
    base = min(ow, oh)
    W = int(min(ow * 0.86, base * (0.92 if ow > oh else 0.82)))
    H = int(W * 0.30)
    pad = int(H * 0.16)
    img = Image.new("RGBA", (W + pad * 2, H + pad * 2), (0, 0, 0, 0))
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([pad, pad + pad // 3, pad + W, pad + H + pad // 3], radius=H // 4,
                                             fill=(0, 0, 0, 150))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(pad // 2)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([pad, pad, pad + W, pad + H], radius=H // 4, fill=(10, 14, 26, 228),
                        outline=accent + (255,), width=max(3, H // 40))
    # icone num circulo com a cor do tema
    r = int(H * 0.34)
    cx, cy = pad + int(H * 0.52), pad + H // 2
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([cx - r * 1.25, cy - r * 1.25, cx + r * 1.25, cy + r * 1.25], fill=accent + (120,))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(r // 3)))
    d = ImageDraw.Draw(img)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=accent + (255,))
    icon = tp["icon"]
    if ev["topic"] == "numero":
        icon = "money" if "R$" in ev["label"] else "tag" if "%" in ev["label"] else "number"
    draw_icon(d, icon, cx, cy, int(r * 0.78))
    # textos: rotulo pequeno do tema + palavra/valor grande
    tx = pad + int(H * 1.02)
    tw = pad + W - tx - int(H * 0.18)
    small = _font("Montserrat-Bold.ttf", max(12, int(H * 0.13)))
    sub = {"cta": "CHAMADA", "numero": "VALOR" if "R$" in ev["label"] else "NÚMERO"}.get(ev["topic"], tp["label"].upper())
    d.text((tx, pad + int(H * 0.2)), sub, font=small, fill=accent + (255,))
    big_txt = ev["label"].upper()
    big = _fit(big_txt, "Anton-Regular.ttf", tw, int(H * 0.46))
    d.text((tx, pad + int(H * 0.62)), big_txt, font=big, fill=(255, 255, 255, 255), anchor="lm")
    img.save(out)
    return out, img.width, img.height


def cover_image(src: Path, out: Path, w: int, h: int) -> Path:
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im = ImageOps.fit(im, (w, h), Image.Resampling.LANCZOS)
        im.save(out, quality=92)
    return out


def pip_image(src: Path, out: Path, ow: int, oh: int, color: str) -> tuple[Path, int, int]:
    """Foto em janela com cantos arredondados, borda na cor do tema e sombra."""
    base = min(ow, oh)
    w = int(base * (0.8 if ow > oh else 0.78))
    h = int(w * 9 / 16) if ow > oh else int(w * 0.75)
    with Image.open(src) as im:
        im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (w, h), Image.Resampling.LANCZOS)
    pad = int(w * 0.04)
    rad = int(w * 0.05)
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + pad // 2, pad + w, pad + h + pad // 2], rad, fill=(0, 0, 0, 160))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(pad // 2)))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], rad, fill=255)
    canvas.paste(im, (pad, pad), mask)
    ImageDraw.Draw(canvas).rounded_rectangle([pad, pad, pad + w, pad + h], rad, outline=_hex(color) + (255,),
                                             width=max(3, w // 160))
    canvas.save(out)
    return out, canvas.width, canvas.height


# --------------------------------------------------------------------------- montagem

def prepare(events: list[dict[str, Any]], cfg: dict[str, Any], out_dir: Path, ow: int, oh: int,
            on_progress=None) -> list[dict[str, Any]]:
    """Resolve o visual de cada evento (biblioteca -> internet -> cartao) e gera os arquivos."""
    c = {**DEFAULTS, **(cfg or {})}
    mode = c.get("mode", "auto")
    vertical = oh > ow
    items = library()
    used: set[str] = set()
    work = out_dir / "broll"
    work.mkdir(parents=True, exist_ok=True)
    ready: list[dict[str, Any]] = []
    drawn: dict[int, Path] = {}
    if not c.get("visual", True):
        return [{**ev} for ev in events if ev["topic"] != "figura"]
    if c.get("ai"):
        drawn = draw_figures(events, work, vertical, on_progress, c.setdefault("notes", []))
    for k, ev in enumerate(events):
        if on_progress:
            on_progress(k / max(1, len(events)), f"Escolhendo imagem {k + 1}/{len(events)}: {ev['label']}")
        tp = TOPICS[ev["topic"]]
        asset: dict[str, Any] | None = None
        want_photo = ev["kind"] == "broll" or mode == "full"
        if k in drawn:
            asset = {"path": drawn[k], "video": False, "source": "ia", "credit": "Figura criada por IA (SD-Turbo, Stability AI)"}
        elif ev["topic"] == "figura":
            continue
        elif ev["topic"] != "numero":
            hit = find_local(ev, items, used) if items else None
            if hit and ev["topic"] != "cta":
                asset = {"path": hit["path"], "video": hit["video"], "source": "biblioteca"}
            elif c.get("online") and want_photo and tp["en"]:
                n = sum(1 for e in ready if e["topic"] == ev["topic"])
                asset = fetch_online(tp["en"], vertical, n)
        ev = dict(ev)
        if asset:
            used.add(str(asset["path"]))
            ev["source"] = asset["source"]
            if asset.get("credit"):
                ev["credit"] = asset["credit"]
            ev["asset_name"] = Path(asset["path"]).name
            display = "card" if mode == "card" else "full"
            if asset["video"]:
                ev.update(display=display, input={"type": "video", "path": str(asset["path"])})
            elif display == "full":
                img = cover_image(Path(asset["path"]), work / f"b{k:02d}.jpg", ow, oh)
                ev.update(display="full", input={"type": "photo", "path": str(img)})
            else:
                img, w, h = pip_image(Path(asset["path"]), work / f"b{k:02d}.png", ow, oh, tp["color"])
                ev.update(display="card", input={"type": "png", "path": str(img), "w": w, "h": h})
        elif c.get("cards", True):
            img, w, h = render_card(ev, work / f"c{k:02d}.png", ow, oh)
            ev.update(source="gerado", display="card", input={"type": "png", "path": str(img), "w": w, "h": h})
        else:
            continue
        ready.append(ev)
    return ready


MAX_FIGURES = 30


def plan_figures(words: list[dict[str, Any]], duration: float, cfg: dict[str, Any],
                 events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Completa o plano com figuras nas frases que nao bateram com nenhum tema, uma a cada tantos segundos."""
    from ...core import storyboard

    c = {**DEFAULTS, **(cfg or {})}
    gap = 11.0 - 7.0 * max(0.05, min(1.0, float(c["density"])))
    start_at = max(2.5, float(c.get("avoid_until") or 0))      # os primeiros segundos sao do rosto de quem fala
    out = list(events)
    for idx in phrases(words):
        ws = [words[i] for i in idx]
        t, end = ws[0]["s"], ws[-1]["e"]
        if len(ws) < 4 or end - t < 1.4 or t < start_at or end > duration - 0.5:
            continue
        if any(t < e["e"] + gap * 0.5 and e["t"] < min(end, t + 3.6) + gap * 0.5 for e in out):
            continue
        n = sum(e["topic"] == "figura" for e in out)
        sounds = TOPICS["figura"]["sfx"]
        out.append({"t": round(t, 3), "e": round(min(end, t + 3.6), 3), "topic": "figura", "word": ws[0]["w"],
                    "label": (storyboard.keyword(ws) or ws[0]["w"])[:28], "phrase": " ".join(w["w"] for w in ws)[:200],
                    "kind": "broll", "motion": None, "sfx": sounds[n % 2] if c.get("sfx", True) else None})
    return sorted(out, key=lambda e: e["t"])


def draw_figures(events: list[dict[str, Any]], work: Path, vertical: bool, on_progress, notes: list[str]) -> dict[int, Path]:
    """Figuras da IA local para os momentos com imagem. Sem IA, devolve {} e explica em notes."""
    from ...core import local_ai
    from ..text2video import writer

    pick = [k for k, e in enumerate(events) if e["kind"] == "broll"][:MAX_FIGURES]
    say = on_progress or (lambda *_: None)
    why = local_ai.problem("image") or local_ai.problem("text")
    if not pick or why:
        if why:
            notes.append(why)
        return {}
    scenes = [{"text": events[k]["phrase"]} for k in pick]
    try:
        writer.art_direct(scenes, "", lambda v, m: say(0.35 * v, m))
        jobs = [(writer.picture_prompt(s, "realista"), work / f"ia{k:02d}.jpg", 1000 + k) for k, s in zip(pick, scenes)
                if s.get("prompt")]
        local_ai.draw(jobs, vertical, lambda v, m: say(0.35 + 0.6 * v, m))
        return {k: work / f"ia{k:02d}.jpg" for k, s in zip(pick, scenes) if s.get("prompt")}
    except local_ai.LocalAIError as e:
        notes.append(str(e))
        return {}


def overlay_graph(events: list[dict[str, Any]], base: str, first_input: int, ow: int, oh: int,
                  fps: float) -> tuple[list[str], list[str], str]:
    """Devolve (argumentos -i, partes do filtro, rotulo final) para compor os b-rolls sobre `base`."""
    args: list[str] = []
    parts: list[str] = []
    cur = base
    n = first_input
    for k, ev in enumerate(events):
        inp = ev.get("input")
        if not inp:
            continue
        s, e = float(ev["t"]), float(ev["e"])
        d = e - s
        fade = 0.18 if ev.get("display") == "full" else 0.22
        common = (f"format=yuva420p,fade=t=in:st=0:d={fade}:alpha=1,fade=t=out:st={max(0.0, d - fade):.3f}:d={fade}:alpha=1,"
                  f"setpts=PTS-STARTPTS+{s:.3f}/TB")
        frames = max(2, int(round(d * fps)))
        if inp["type"] == "photo":
            args += ["-i", inp["path"]]
            zin = 0.07 if k % 2 == 0 else -0.07     # alterna aproximar/afastar (Ken Burns)
            z = f"1+{abs(zin):.3f}*on/{frames}" if zin > 0 else f"{1 + abs(zin):.3f}-{abs(zin):.3f}*on/{frames}"
            parts.append(f"[{n}:v]scale={ow * 2}:{oh * 2}:flags=lanczos,zoompan=z='{z}':d={frames}"
                         f":x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s={ow}x{oh}:fps={fps:g},{common}[bv{k}]")
            pos = "x=0:y=0"
        elif inp["type"] == "video":
            args += ["-ss", "0", "-t", f"{d + 0.1:.3f}", "-i", inp["path"]]
            if ev.get("display") == "card":
                pw = int(min(ow, oh) * (0.9 if ow > oh else 0.78)) // 2 * 2
                ph = (int(pw * 9 / 16) if ow > oh else int(pw * 0.75)) // 2 * 2
                b = max(4, pw // 120) // 2 * 2
                parts.append(f"[{n}:v]fps={fps:g},scale={pw}:{ph}:force_original_aspect_ratio=increase,crop={pw}:{ph},"
                             f"setsar=1,pad={pw + 2 * b}:{ph + 2 * b}:{b}:{b}:color={TOPICS[ev['topic']]['color']},{common}[bv{k}]")
                pos = f"x=(W-w)/2:y={int(oh * (0.1 if ow > oh else 0.16))}"
            else:
                parts.append(f"[{n}:v]fps={fps:g},scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},"
                             f"setsar=1,{common}[bv{k}]")
                pos = "x=0:y=0"
        else:
            args += ["-loop", "1", "-framerate", f"{fps:g}", "-t", f"{d:.3f}", "-i", inp["path"]]
            parts.append(f"[{n}:v]{common}[bv{k}]")
            y0 = int(oh * (0.07 if ow > oh else 0.14))
            slide = int(oh * 0.05)
            # horizontal: cartao alterna esquerda/direita para nao ficar em cima do rosto (centro)
            x = "(W-w)/2" if oh >= ow else (f"{int(ow * 0.03)}" if k % 2 == 0 else f"W-w-{int(ow * 0.03)}")
            pos = f"x={x}:y='{y0}+{slide}*pow(max(0,1-(t-{s:.3f})/0.28),2)'"
        out = f"[ov{k}]"
        parts.append(f"{cur}[bv{k}]overlay={pos}:eof_action=pass:enable='between(t,{s:.3f},{e:.3f})'{out}")
        cur = out
        n += 1
    return args, parts, cur


def motion_entries(events: list[dict[str, Any]], duration: float, intensity: float = 1.0) -> tuple[list[dict], list[dict]]:
    """Zooms de enfase e tremidas na hora da palavra (so quando o rosto esta visivel = cartao)."""
    zooms, shakes = [], []
    for ev in events:
        if ev.get("display") == "full" or not ev.get("motion"):
            continue
        s = max(0.0, ev["t"] - 0.05)
        if ev["motion"] == "punch":
            zooms.append({"s": s, "e": min(duration, ev["t"] + 1.1), "z": 0.1 * intensity, "ramp": 0.12})
        elif ev["motion"] == "shake":
            e = min(duration, ev["t"] + 0.45)
            zooms.append({"s": s, "e": e + 0.1, "z": 0.06, "ramp": 0.05})
            shakes.append({"s": s, "e": e, "a": 0.012 * intensity})
    return zooms, shakes


def sfx_events(events: list[dict[str, Any]], volume: float) -> list[dict[str, Any]]:
    offs = {"whoosh": -0.32, "swipe": -0.12, "riser": -1.6}
    out = []
    for ev in events:
        if not ev.get("sfx"):
            continue
        out.append({"t": round(max(0.0, ev["t"] + offs.get(ev["sfx"], 0.0)), 3), "sound": ev["sfx"],
                    "vol": round(volume * (0.8 if ev["sfx"] in ("boom", "riser", "glitch") else 1.0), 3),
                    "topic": ev["topic"]})
    return out


def public_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    keys = ("t", "e", "topic", "label", "word", "phrase", "kind", "display", "source", "asset_name", "credit", "sfx",
            "motion")
    return [{k: ev.get(k) for k in keys if ev.get(k) is not None} | {"topic_label": TOPICS[ev["topic"]]["label"]}
            for ev in events]


def topics_public() -> dict[str, Any]:
    return {k: {"label": v["label"], "color": v["color"], "sfx": v["sfx"], "folder": k} for k, v in TOPICS.items()
            if k not in ("numero", "figura")}
