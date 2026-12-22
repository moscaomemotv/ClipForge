"""Legendas: quebra em blocos, estilos/presets e exportacao ASS, SRT e VTT.

O formato interno e uma lista de blocos:
    {"s": 1.20, "e": 2.35, "words": [{"w": "Ola", "s": 1.2, "e": 1.5, "emph": false}, ...]}
A UI edita esse JSON; o ASS so e gerado na hora de exportar/renderizar.
"""
from __future__ import annotations

import re
from typing import Any

STRONG_PUNCT = re.compile(r"[.!?…]$")
WEAK_PUNCT = re.compile(r"[,;:]$")

DEFAULT_STYLE: dict[str, Any] = {
    "preset": "viral",
    "font": "Montserrat",
    "size": 78,                 # referencia: video com lado menor = 1080 px
    "bold": True,
    "uppercase": True,
    "primary": "#FFFFFF",
    "highlight": "#FFE600",
    "outline_color": "#000000",
    "outline": 6,
    "shadow": 2,
    "box": False,
    "box_color": "#000000",
    "box_opacity": 0.6,
    "position": "bottom",       # bottom | middle | top
    "margin_v": 22,             # % da altura a partir da borda (zona segura Reels/TikTok/Shorts)
    "margin_h": 8,              # % da largura em cada lado
    "animation": "highlight",   # none | fade | pop | highlight | karaoke | word
    "words_per_block": 3,
    "max_chars": 22,
    "glow": 0,                  # desfoque do contorno (brilho neon); 0 = sem brilho
}

PRESETS: dict[str, dict[str, Any]] = {
    "viral": {"animation": "pop", "font": "Montserrat Black", "size": 92, "uppercase": True,
              "highlight": "#FFE600", "words_per_block": 3, "max_chars": 20, "outline": 7},
    "karaoke": {"animation": "karaoke", "font": "Montserrat", "size": 70, "uppercase": False,
                "highlight": "#00E5FF", "words_per_block": 6, "max_chars": 30, "outline": 5},
    "highlight": {"animation": "highlight", "font": "Anton", "size": 84, "uppercase": True,
                  "bold": False, "highlight": "#39FF14", "words_per_block": 3, "max_chars": 20},
    "word": {"animation": "word", "font": "Bebas Neue", "size": 120, "uppercase": True, "bold": False,
             "highlight": "#FFFFFF", "words_per_block": 1, "max_chars": 14, "position": "middle",
             "margin_v": 0, "outline": 8},
    "minimal": {"animation": "fade", "font": "Poppins", "size": 56, "uppercase": False, "bold": True,
                "outline": 0, "shadow": 0, "box": True, "box_opacity": 0.55, "words_per_block": 8,
                "max_chars": 34, "margin_v": 14},
}

FONT_FILES = ["Montserrat", "Montserrat ExtraBold", "Montserrat Black", "Anton", "Bebas Neue", "Poppins", "Instrument Serif",
              "Luckiest Guy", "Bangers", "Russo One", "Permanent Marker", "Pacifico", "Archivo Black"]


def resolve_style(style: dict[str, Any] | None) -> dict[str, Any]:
    style = dict(style or {})
    preset = style.get("preset") or DEFAULT_STYLE["preset"]
    merged = {**DEFAULT_STYLE, **PRESETS.get(preset, {}), **{k: v for k, v in style.items() if v is not None}}
    merged["preset"] = preset
    return merged


# ---------------------------------------------------------------- blocos

def build_blocks(words: list[dict[str, Any]], words_per_block: int = 3, max_chars: int = 22,
                 max_gap: float = 0.6, max_dur: float = 3.5) -> list[dict[str, Any]]:
    words = join_symbols(words)
    blocks: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []

    def flush():
        if cur:
            blocks.append({"s": cur[0]["s"], "e": cur[-1]["e"],
                           "words": [{"w": w["w"], "s": w["s"], "e": w["e"], "emph": bool(w.get("emph"))}
                                     for w in cur]})
            cur.clear()

    for w in words:
        if cur:
            text_len = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            gap = w["s"] - cur[-1]["e"]
            if (len(cur) >= words_per_block or text_len > max_chars or gap > max_gap
                    or w["e"] - cur[0]["s"] > max_dur):
                flush()
        cur.append(w)
        if STRONG_PUNCT.search(w["w"]) or (WEAK_PUNCT.search(w["w"]) and len(cur) >= 2):
            flush()
    flush()
    blocks = _no_orphans(blocks, words_per_block, max_chars, max_gap, max_dur)
    # Evita que um bloco "pisque": estende ate o proximo se o vao for pequeno.
    for a, b in zip(blocks, blocks[1:]):
        if 0 < b["s"] - a["e"] < 0.25:
            a["e"] = b["s"]
    return blocks


def join_symbols(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """O reconhecimento de fala separa "R" "$" "500" ou "50" "%": na legenda isso e uma palavra so."""
    out: list[dict[str, Any]] = []
    for w in words:
        t = str(w["w"]).strip()
        prev = out[-1]["w"] if out else ""
        if out and ((re.fullmatch(r"(?:R|US)", prev) and t.startswith("$"))
                    or (re.fullmatch(r"(?:R|US)?\$", prev) and t[:1].isdigit())
                    or (prev[-1:].isdigit() and t[:1] == "%")):
            out[-1] = {**out[-1], "w": prev + t, "e": w["e"], "emph": bool(out[-1].get("emph") or w.get("emph"))}
        else:
            out.append({**w, "w": t} if t else w)
    return out


def _no_orphans(blocks: list[dict[str, Any]], per_block: int, max_chars: int, max_gap: float,
                max_dur: float) -> list[dict[str, Any]]:
    """Palavra que sobrou sozinha no fim da frase junta com o bloco anterior ou puxa uma palavra dele."""
    if per_block < 2:
        return blocks
    out: list[dict[str, Any]] = []
    for b in blocks:
        p = out[-1] if out else None
        if p and len(b["words"]) == 1 and not STRONG_PUNCT.search(p["words"][-1]["w"]) and b["s"] - p["e"] <= max_gap:
            both = p["words"] + b["words"]
            if len(both) <= per_block and len(" ".join(w["w"] for w in both)) <= max_chars * 1.25 \
                    and b["e"] - p["s"] <= max_dur:
                out[-1] = {"s": p["s"], "e": b["e"], "words": both}
                continue
            if len(p["words"]) >= 3 and not WEAK_PUNCT.search(p["words"][-1]["w"]) \
                    and len(p["words"][-1]["w"]) + len(b["words"][0]["w"]) < max_chars:
                last = p["words"][-1]
                out[-1] = {"s": p["s"], "e": p["words"][-2]["e"], "words": p["words"][:-1]}
                b = {"s": last["s"], "e": b["e"], "words": [last] + b["words"]}
        out.append(b)
    return out


def normalize_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Valida blocos vindos da UI (ordem, tempos, palavras vazias)."""
    clean = []
    for b in blocks:
        words = [w for w in b.get("words", []) if str(w.get("w", "")).strip()]
        if not words:
            continue
        s, e = float(b.get("s", words[0]["s"])), float(b.get("e", words[-1]["e"]))
        if e <= s:
            e = s + 0.3
        ws = []
        for w in words:
            ws_s = min(max(float(w["s"]), s), e)
            ws_e = min(max(float(w["e"]), ws_s), e)
            ws.append({"w": str(w["w"]).strip(), "s": ws_s, "e": ws_e, "emph": bool(w.get("emph"))})
        clean.append({"s": s, "e": e, "words": ws})
    clean.sort(key=lambda b: b["s"])
    return clean


def block_text(block: dict[str, Any], uppercase: bool = False) -> str:
    t = " ".join(w["w"] for w in block["words"])
    return t.upper() if uppercase else t


# ---------------------------------------------------------------- tempo

def _ts_srt(t: float) -> str:
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ts_ass(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    h, cs = divmod(cs, 360000)
    m, cs = divmod(cs, 6000)
    s, cs = divmod(cs, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def to_srt(blocks: list[dict[str, Any]], uppercase: bool = False) -> str:
    out = []
    for i, b in enumerate(blocks, 1):
        out.append(f"{i}\n{_ts_srt(b['s'])} --> {_ts_srt(b['e'])}\n{block_text(b, uppercase)}\n")
    return "\n".join(out)


def to_vtt(blocks: list[dict[str, Any]], uppercase: bool = False) -> str:
    out = ["WEBVTT", ""]
    for b in blocks:
        out.append(f"{_ts_srt(b['s']).replace(',', '.')} --> {_ts_srt(b['e']).replace(',', '.')}")
        out.append(block_text(b, uppercase))
        out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- ASS

def ass_color(hex_color: str, alpha: float = 0.0) -> str:
    """#RRGGBB -> &HAABBGGRR (alpha 0 = opaco)."""
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = h[0:2], h[2:4], h[4:6]
    a = int(round(max(0.0, min(1.0, alpha)) * 255))
    return f"&H{a:02X}{b}{g}{r}".upper()


def _tag_color(hex_color: str) -> str:
    h = hex_color.lstrip("#")
    return f"&H{h[4:6]}{h[2:4]}{h[0:2]}&".upper()


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _wrap(words: list[str], max_chars: int) -> list[int]:
    """Indices onde inserir quebra de linha (no maximo 2 linhas)."""
    total = sum(len(w) + 1 for w in words) - 1
    if total <= max_chars or len(words) < 2:
        return []
    best, best_diff, acc = 1, 10 ** 9, 0
    for i in range(1, len(words)):
        acc += len(words[i - 1]) + 1
        diff = abs(acc - (total - acc))
        if diff < best_diff:
            best, best_diff = i, diff
    return [best]


def to_ass(blocks: list[dict[str, Any]], width: int, height: int,
           style: dict[str, Any] | None = None, extra_events: list[str] | None = None,
           extra_styles: list[str] | None = None) -> str:
    st = resolve_style(style)
    scale = min(width, height) / 1080
    size = int(round(st["size"] * scale))
    outline = round(st["outline"] * scale, 1)
    shadow = round(st["shadow"] * scale, 1)
    align = {"bottom": 2, "middle": 5, "top": 8}.get(st["position"], 2)
    margin_v = int(height * st["margin_v"] / 100) if align != 5 else 0
    margin_h = int(width * st["margin_h"] / 100)
    anim = st["animation"]
    upper = st["uppercase"]
    glow = float(st.get("glow") or 0) * scale
    glow_tag = f"{{\\blur{glow:.1f}}}" if glow > 0 else ""
    hl = _tag_color(st["highlight"])
    base = _tag_color(st["primary"])

    if st["box"]:
        border_style, out_col = 3, ass_color(st["box_color"], 1 - st["box_opacity"])
        back_col = out_col
        outline = max(outline, round(14 * scale, 1))
    else:
        border_style, out_col = 1, ass_color(st["outline_color"])
        back_col = ass_color("#000000", 0.4)

    primary = ass_color(st["highlight"] if anim == "karaoke" else st["primary"])
    secondary = ass_color(st["primary"])
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Main,{st['font']},{size},{primary},{secondary},{out_col},{back_col},{-1 if st['bold'] else 0},0,0,0,100,100,0,0,{border_style},{outline},{shadow},{align},{margin_h},{margin_h},{margin_v},1
{chr(10).join(extra_styles or []) + chr(10) if extra_styles else ""}Style: Title,{st['font']},{int(size * 1.15)},{ass_color('#FFFFFF')},{ass_color('#FFFFFF')},{ass_color('#000000')},{ass_color('#000000', 0.5)},-1,0,0,0,100,100,0,0,1,{outline},{shadow},8,{margin_h},{margin_h},{int(height * 0.08)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events: list[str] = []

    def ev(s: float, e: float, text: str, layer: int = 0) -> None:
        if e - s >= 0.01:
            events.append(f"Dialogue: {layer},{_ts_ass(s)},{_ts_ass(e)},Main,,0,0,0,,{glow_tag}{text}")

    for b in blocks:
        words = [(_esc(w["w"].upper() if upper else w["w"]), w) for w in b["words"]]
        breaks = _wrap([t for t, _ in words], st["max_chars"])

        def join(parts: list[str]) -> str:
            return "".join((r"\N" if i in breaks else (" " if i else "")) + p for i, p in enumerate(parts))

        def colored(i_active: int | None) -> list[str]:
            parts = []
            for i, (t, w) in enumerate(words):
                if i == i_active:
                    parts.append(f"{{\\c{hl}}}{t}{{\\c{base}}}")
                elif w.get("emph"):
                    parts.append(f"{{\\c{hl}}}{t}{{\\c{base}}}")
                else:
                    parts.append(t)
            return parts

        if anim == "karaoke":
            parts = []
            for i, (t, w) in enumerate(words):
                nxt = words[i + 1][1]["s"] if i + 1 < len(words) else b["e"]
                dur = max(1, int(round((min(nxt, b["e"]) - w["s"]) * 100)))
                lead = ""
                if i == 0 and w["s"] > b["s"]:
                    lead = f"{{\\k{int(round((w['s'] - b['s']) * 100))}}}"
                parts.append(f"{lead}{{\\kf{dur}}}{t}")
            ev(b["s"], b["e"], join(parts))
        elif anim in ("highlight", "pop"):
            for i, (_, w) in enumerate(words):
                s = b["s"] if i == 0 else w["s"]
                e = words[i + 1][1]["s"] if i + 1 < len(words) else b["e"]
                prefix = ""
                if anim == "pop" and i == 0:
                    prefix = r"{\fscx75\fscy75\t(0,110,\fscx106\fscy106)\t(110,180,\fscx100\fscy100)}"
                parts = colored(i)
                if anim == "pop":
                    t_act = words[i][0]
                    parts[i] = (f"{{\\c{hl}\\fscx112\\fscy112}}{t_act}"
                                f"{{\\c{base}\\fscx100\\fscy100}}")
                ev(s, e, prefix + join(parts))
        elif anim == "word":
            for i, (t, w) in enumerate(words):
                e = words[i + 1][1]["s"] if i + 1 < len(words) else b["e"]
                col = f"{{\\c{hl}}}" if w.get("emph") else ""
                ev(w["s"], e, r"{\fscx70\fscy70\t(0,90,\fscx110\fscy110)\t(90,150,\fscx100\fscy100)}" + col + t)
        elif anim == "fade":
            ev(b["s"], b["e"], r"{\fad(120,120)}" + join(colored(None)))
        else:
            ev(b["s"], b["e"], join(colored(None)))

    return header + "\n".join(events + (extra_events or [])) + "\n"


def title_event(text: str, start: float, end: float) -> str:
    """Titulo animado (cresce com fade no topo da tela) para o Auto-Editor."""
    return (f"Dialogue: 1,{_ts_ass(start)},{_ts_ass(end)},Title,,0,0,0,,"
            f"{{\\fad(250,300)\\fscx85\\fscy85\\t(0,260,\\fscx100\\fscy100)}}{_esc(text)}")
