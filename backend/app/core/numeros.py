"""Numeros por extenso -> algarismos, na lista de palavras da transcricao.

O Parakeet escreve "duzentos e cinquenta reais"; as legendas, o B-roll e as cenas de numero do ClipForge
procuram algarismos ("250 reais", "80%"). Numeros de um a nove continuam por extenso, como se escreve em
portugues, a nao ser antes de uma unidade ("5 mil", "3%").
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any

UNITS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7,
         "oito": 8, "nove": 9}
TEENS = {"dez": 10, "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
         "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19}
TENS = {"vinte": 20, "trinta": 30, "quarenta": 40, "cinquenta": 50, "sessenta": 60, "setenta": 70,
        "oitenta": 80, "noventa": 90}
HUNDREDS = {"cem": 100, "cento": 100, "duzentos": 200, "duzentas": 200, "trezentos": 300, "trezentas": 300,
            "quatrocentos": 400, "quatrocentas": 400, "quinhentos": 500, "quinhentas": 500, "seiscentos": 600,
            "seiscentas": 600, "setecentos": 700, "setecentas": 700, "oitocentos": 800, "oitocentas": 800,
            "novecentos": 900, "novecentas": 900}
MAX_GAP = 0.6   # s; pausa maior que isso separa dois numeros
_TAIL = re.compile(r"[^\w%]+$")


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def _below_1000(toks: list[str], i: int) -> tuple[int, int]:
    """Le um numero de 1 a 999 a partir de i. Devolve (valor, proximo indice); valor 0 = nao e numero."""
    start, total = i, 0
    for table in (HUNDREDS, {**TENS, **TEENS}, UNITS):
        j = i
        if total:                       # as partes seguintes vem ligadas por "e": cento e vinte e cinco
            if j >= len(toks) or toks[j] != "e":
                continue
            j += 1
        if j < len(toks) and toks[j] in table:
            total += table[toks[j]]
            i = j + 1
            if toks[j] in TEENS or toks[j] == "cem":
                break
    return (total, i) if total else (0, start)


def _number(toks: list[str], i: int) -> tuple[int, int, bool]:
    """(valor, proximo indice, escrever como "N mil")."""
    value, j = _below_1000(toks, i)
    if j < len(toks) and toks[j] == "mil":
        value, j = (value or 1) * 1000, j + 1
        k = j + 1 if j < len(toks) and toks[j] == "e" else j
        rest, end = _below_1000(toks, k)
        if rest:
            return value + rest, end, False
        return value, j, True
    return value, j, False


def digits(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(words):
        # um numero composto nao atravessa pontuacao nem pausa longa
        end = i + 1
        while end < len(words) and end - i < 10 and not _TAIL.search(words[end - 1]["w"]) \
                and words[end]["s"] - words[end - 1]["e"] <= MAX_GAP:
            end += 1
        toks = [_TAIL.sub("", _norm(w["w"])) for w in words[i:end]]
        value, used, thousands = _number(toks, 0)
        percent = value and (toks[used:used + 2] == ["por", "cento"] or toks[used:used + 1] == ["porcento"])
        unit = toks[used] if value and used < len(toks) else ""
        if not value or (value == 1000 and used == 1) or \
                (value < 10 and not percent and unit not in ("milhoes", "bilhoes")):
            out.append(words[i])
            i += 1
            continue
        if thousands:
            texts = [str(value // 1000), "mil"]
        elif value >= 1000 and not 1900 <= value <= 2099:   # 2026 e ano; 2.500 e quantidade
            texts = [f"{value:,}".replace(",", ".")]
        else:
            texts = [str(value)]
        if percent:
            texts[-1] += "%"
            used += 1 if toks[used] == "porcento" else 2
        group = words[i:i + used]
        tail = _TAIL.search(group[-1]["w"])
        texts[-1] += tail.group(0) if tail else ""
        p = min(w.get("p", 1.0) for w in group)
        # "10 mil" sao duas palavras: a divisao fica no comeco do "mil" falado
        cut = group[-1]["s"] if len(texts) == 2 else group[-1]["e"]
        out.append({"w": texts[0], "s": group[0]["s"], "e": cut, "p": p})
        if len(texts) == 2:
            out.append({"w": texts[1], "s": cut, "e": group[-1]["e"], "p": p})
        i += used
    return out
