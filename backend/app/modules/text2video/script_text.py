"""Limpa roteiros colados do ChatGPT, Gemini, Claude etc.: fica so o que o narrador fala.

Esses textos vem com titulo, "**Cena 1**", "[Imagem: ...]", "Narrador:", marcacao de tempo, emojis, tabela e
hashtags. Sem esta limpeza tudo isso era lido em voz alta e aparecia na legenda.
"""
from __future__ import annotations

import re

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2190-\u21FF\uFE0F\u200D\u20E3]+")
_SPEECH = r"narra(?:dor(?:a)?|[cç][aã]o)|locu(?:tor(?:a)?|[cç][aã]o)|voz(?: em off)?|voice ?over|off|[aá]udio|fala|texto falado|apresentador(?:a)?"
_SPEECH_RX = re.compile(rf"^(?:{_SPEECH})(?:\s*\([^)]*\))?\s*:\s*(.*)$", re.I)
# instrucoes de edicao: nunca sao faladas
_DROP_RX = re.compile(
    r"^(?:visual|v[ií]deo|imagens?|cenas?|tela|texto (?:na|em) tela|texto|legenda|m[uú]sica|trilha(?: sonora)?|sfx|som|sons|"
    r"efeitos?(?: sonoros?| visuais?)?|c[aâ]mera|transi[cç][aã]o|dura[cç][aã]o(?: estimada)?|tempo(?: estimado)?|formato|hashtags?|"
    r"descri[cç][aã]o|thumbnail|capa|tom(?: de voz)?|p[uú]blico(?:-alvo)?|b-?roll|edi[cç][aã]o|dica de edi[cç][aã]o|"
    r"observa[cç][aã]o|obs|nota|prompt(?: de imagem)?|cta visual)\s*(?:\d+)?\s*(?:\([^)]*\))?\s*:", re.I)
_TITLE_RX = re.compile(r"^(?:t[ií]tulo(?: do v[ií]deo)?|title)\s*:\s*(.+)$", re.I)
# linha que e so um rotulo de parte: "Cena 1 - Abertura", "Gancho (0-3s)", "Parte 2:", "Introducao"
_LABEL_RX = re.compile(
    r"^(?:cena|parte|bloco|take|se[cç][aã]o|cap[ií]tulo)\s*\d+\b[^.!?]{0,60}$|"
    r"^(?:gancho|abertura|introdu[cç][aã]o|intro|desenvolvimento|conte[uú]do|conclus[aã]o|encerramento|final|fechamento|cta|hook|"
    r"chamada para a[cç][aã]o|roteiro(?: completo| do v[ií]deo)?|narra[cç][aã]o)\s*(?:\([^)]*\))?\s*:?$", re.I)
_CLOCK = r"\d{1,2}:\d{2}"
_SECS = r"\s*(?:s|seg|segundos)\b"
_TO = r"\s*(?:-|–|—|a|até)\s*"
# "[0:00 - 0:05]", "(0-3s)", "0:00-0:05 |", "0:12 -". Numero de frase ("10 a 15 pessoas", "10:30 da manhã") fica.
_TIME_RX = re.compile(
    rf"^\s*(?:[\[(]\s*(?:{_CLOCK}|\d{{1,3}})(?:{_SECS})?(?:{_TO}(?:{_CLOCK}|\d{{1,3}})(?:{_SECS})?)?\s*[\])]|"
    rf"{_CLOCK}{_TO}{_CLOCK}|\d{{1,3}}(?:{_SECS})?{_TO}\d{{1,3}}{_SECS}|{_CLOCK}(?=\s*[|:–—-]))\s*[:|–—-]?\s*", re.I)
_CHAT_START = re.compile(r"^(?:claro|com certeza|perfeito|[oó]timo|aqui est[aá]|aqui vai|segue(?: abaixo)?|beleza)\b.{0,140}"
                         r"(?:roteiro|v[ií]deo|texto|vers[aã]o|narra[cç][aã]o)\b.{0,80}[:!.]?$", re.I)
_CHAT_END = re.compile(r"^(?:se quiser|quer que eu|posso (?:tamb[eé]m )?(?:criar|adaptar|fazer|gerar)|gostaria que eu|"
                       r"me (?:avise|diga) se)\b", re.I)
_NUM_ITEM = re.compile(r"^(\d{1,2})[.)ºª]\s+(?=\S)")
_ORD = ["Primeiro", "Segundo", "Terceiro", "Quarto", "Quinto", "Sexto", "Sétimo", "Oitavo", "Nono", "Décimo"]


def _unmark(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\(https?://[^)]+\)", r"\1", s)            # link markdown
    s = _EMOJI.sub(" ", s)
    s = re.sub(r"\*+|__+|`+|~~", "", s)
    s = re.sub(r"^\s*(?:>\s*)+", "", s)
    s = re.sub(r"^\s*[-•–—·]\s+", "", s)
    return re.sub(r"\s+", " ", s).strip()


def _drop_directions(s: str) -> str:
    """[qualquer coisa] e (som de suspense) sao instrucoes. Parenteses com fala normal ficam."""
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\((?=[^)]*\b(?:som|sons|m[uú]sica|trilha|pausa|efeito|imagem|cena|corte|zoom|tela|sussurr|voz|tom|c[aâ]mera|"
               r"sil[eê]ncio|fade|v[ií]deo|\d+\s*s(?:eg|egundos)?)\b)[^)]*\)", " ", s, flags=re.I)
    return re.sub(r"\s+", " ", s).strip()


def _table(lines: list[str]) -> list[str]:
    """Roteiro em tabela markdown: fica so a coluna da narracao."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        if not (lines[i].strip().startswith("|") and i + 1 < len(lines) and re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", lines[i + 1])):
            out.append(lines[i])
            i += 1
            continue
        head = [_unmark(c).lower() for c in lines[i].strip().strip("|").split("|")]
        col = next((k for k, c in enumerate(head) if re.search(r"narra|fala|locu|[aá]udio|voz|off", c)), None)
        if col is None:
            col = next((k for k, c in enumerate(head) if re.search(r"texto|roteiro", c)), len(head) - 1)
        i += 2
        while i < len(lines) and lines[i].strip().startswith("|"):
            cells = lines[i].strip().strip("|").split("|")
            if col < len(cells):
                out.append(re.sub(r"<br\s*/?>", " ", cells[col]))
            i += 1
    return out


def parse(text: str) -> tuple[list[str], str]:
    """(linhas faladas, titulo encontrado)."""
    raw = _table((text or "").replace("\r", "").splitlines())
    title = ""
    items: list[tuple[str, str]] = []              # (tipo, texto): fala | livre | rotulo
    for ln in raw:
        if not ln.strip() or re.fullmatch(r"\s*[-*_=]{3,}\s*", ln):
            continue
        heading = bool(re.match(r"^\s*#{1,6}\s", ln))
        s = _unmark(re.sub(r"^\s*#{1,6}\s+", "", ln))
        if re.fullmatch(r"(?:#[\w\u00C0-\u017F]+[\s,]*)+", s):          # so hashtags
            continue
        s = _TIME_RX.sub("", s)
        s = _drop_directions(s)
        m = _TITLE_RX.match(s)
        if m:
            title = title or m.group(1).strip(" \"“”'")
            continue
        if not re.search(r"\w", s):
            continue
        m = _SPEECH_RX.match(s)
        if m:
            items.append(("fala", m.group(1).strip(" \"“”")))
            continue
        if _DROP_RX.match(s) or _LABEL_RX.match(s) or heading:
            if heading and not title and not items and not _LABEL_RX.match(s):
                title = s.strip(" \"“”:")
            items.append(("rotulo", ""))
            continue
        items.append(("livre", s.strip("\"“”") if s[:1] in "\"“" and s[-1:] in "\"”" else s))
    while items and items[0][0] == "livre" and _CHAT_START.match(items[0][1]):
        items.pop(0)
    while items and (items[-1][0] == "rotulo" or (items[-1][0] == "livre" and _CHAT_END.match(items[-1][1]))):
        items.pop()
    if any(k == "fala" for k, _ in items):
        # roteiro com "Narrador:": o texto solto so conta quando continua uma fala
        lines, on = [], False
        for k, s in items:
            on = True if k == "fala" else False if k == "rotulo" else on
            if on and s:
                lines.append(s)
    else:
        lines = [s for k, s in items if k == "livre"]
    nums = [i for i, s in enumerate(lines) if _NUM_ITEM.match(s)]
    if len(nums) >= 2:                              # "1. Corte..." -> "Primeiro: corte..."
        for i in nums:
            n = int(_NUM_ITEM.match(lines[i]).group(1))  # type: ignore[union-attr]
            rest = _NUM_ITEM.sub("", lines[i])
            lines[i] = f"{_ORD[n - 1]}: {rest}" if 1 <= n <= 10 else rest
    # hashtags no fim de uma linha falada
    lines = [re.sub(r"(?:\s*#[\w\u00C0-\u017F]+)+\s*$", "", s).strip() for s in lines]
    return [s for s in lines if re.search(r"\w", s)], title[:120]


def clean(text: str) -> str:
    """Roteiro numa linha so, cada linha terminando em pontuacao."""
    return " ".join(ln if ln[-1] in ".!?…:;," else ln + "." for ln in parse(text)[0])
