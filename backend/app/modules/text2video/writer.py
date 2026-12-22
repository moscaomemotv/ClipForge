"""Roteirista e diretor de arte: usam a IA de texto local (core/local_ai.py).

  write_script: ideia curta -> roteiro falado no tom e na duracao pedidos
  art_direct  : cenas prontas -> o que desenhar em cada uma (prompt em ingles) e o que buscar nos bancos de foto
"""
from __future__ import annotations

import re
from typing import Any, Callable

from ...core import local_ai
from . import script_text

Progress = Callable[[float, str], None]

# clima = trilha (core/music.py); estilo = figura; voz = instrucao do roteiro
TONES: dict[str, dict[str, str]] = {
    "dark": {"label": "Canal dark (mistério)", "music": "suspense", "style": "sombrio",
             "voice": "narrador de canal dark: misterioso e tenso, cria curiosidade e segura a revelação até o fim"},
    "curiosidades": {"label": "Curiosidades", "music": "calmo", "style": "cinema",
                     "voice": "apresentador de curiosidades: surpreendente, claro e leve"},
    "historia": {"label": "História narrada", "music": "suspense", "style": "cinema",
                 "voice": "contador de histórias: começo, conflito e desfecho, com imagens fortes"},
    "educativo": {"label": "Educativo", "music": "calmo", "style": "ilustracao",
                  "voice": "professor que explica simples, passo a passo, com um exemplo do dia a dia"},
    "motivacional": {"label": "Motivacional", "music": "inspirador", "style": "cinema",
                     "voice": "motivacional: direto, emocional, fala com a pessoa usando você"},
    "vendas": {"label": "Vendas", "music": "energia", "style": "realista",
               "voice": "vendedor honesto: mostra a dor, a solução e chama para a ação, sem prometer resultado garantido"},
}
STYLES: dict[str, dict[str, str]] = {
    "cinema": {"label": "Cinematográfico", "prompt": "cinematic film still, dramatic lighting, highly detailed, 35mm"},
    "sombrio": {"label": "Sombrio (dark)", "prompt": "dark moody cinematic film still, deep shadows, fog, volumetric light, "
                                                     "muted colors, highly detailed"},
    "realista": {"label": "Foto realista", "prompt": "professional photograph, natural light, sharp focus, vivid colors"},
    "ilustracao": {"label": "Ilustração", "prompt": "flat vector illustration, clean shapes, bold colors, simple background"},
    "anime": {"label": "Anime", "prompt": "anime background art, painted scenery, vibrant colors, detailed"},
    "3d": {"label": "3D", "prompt": "3d render, soft studio lighting, smooth materials, octane render"},
}
LENGTHS = {30: "30 segundos", 60: "1 minuto", 90: "1 min e meio", 180: "3 minutos"}
WORDS_PER_S = 2.35


def tone(key: str | None) -> dict[str, str]:
    return TONES.get(key or "", TONES["curiosidades"])


def write_script(idea: str, tone_key: str = "dark", seconds: int = 60,
                 progress: Progress = lambda *_: None) -> tuple[str, str]:
    """(titulo, roteiro com uma frase por linha)."""
    seconds = min(LENGTHS, key=lambda s: abs(s - int(seconds or 60)))
    words = int(seconds * WORDS_PER_S)
    lines = max(5, round(words / 11))
    system = ("Você é roteirista de vídeos do YouTube e do TikTok e escreve em português do Brasil, em linguagem falada. "
              "Só afirme fatos que você tem certeza que são verdadeiros. Não invente nomes, datas, números, estudos nem citações. "
              "Quando não tiver certeza, fale de forma geral.")
    user = (f"Escreva a narração de um vídeo sobre: {idea.strip()[:800]}\n\n"
            f"Tom: {tone(tone_key)['voice']}.\n"
            f"Tamanho: exatamente {lines} frases, cada uma com 12 a 18 palavras. Desenvolva o assunto, sem encurtar.\n"
            "Regras: a primeira frase é um gancho que prende em 3 segundos. Cada frase numa linha. "
            "Fale com 'você' sem supor se é homem ou mulher. Não repita ideias. A última frase convida a pessoa a comentar ou seguir o canal. "
            "Escreva só o texto que será falado, sem emojis, sem marcações, sem nomes de cenas.\n\n"
            "Comece com uma linha 'Título: ' seguida do título (até 8 palavras) e depois a narração.")
    budget = int(words * 2.6) + 80
    fresh = not local_ai.installed("text")
    lo = 0.7 if fresh else 0.05
    with local_ai.Writer(lambda v, m: progress(lo * v, m)) as ai:
        progress(lo, "Escrevendo o roteiro...")
        text = ai.ask(system, user, budget, 0.7,
                      lambda n: progress(lo + (0.99 - lo) * min(1, n / (words * 1.6)), "Escrevendo o roteiro..."))
    spoken, title = script_text.parse(text)
    if len(" ".join(spoken).split()) < 15:
        raise local_ai.LocalAIError("A IA não conseguiu escrever sobre isso. Tente explicar a ideia com mais detalhes.")
    if spoken[-1][-1] not in ".!?…" and len(spoken) > 3:       # parou no meio da ultima frase
        spoken.pop()
    return title, "\n".join(spoken)


_ROW = re.compile(r"^\W*(\d{1,3})\W+(.+)$")


def parse_shots(text: str) -> dict[int, tuple[str, str]]:
    """Linhas "3. prompt | busca" -> {3: (prompt, busca)}."""
    out: dict[int, tuple[str, str]] = {}
    for ln in text.splitlines():
        m = _ROW.match(ln.strip())
        if not m:
            continue
        shot, _, q = m.group(2).rpartition("=>")[2].partition("|")      # antes do "=>" vem o comeco da fala (ancora)
        shot, q = (re.sub(r"[*_`\"]+", "", x).strip(" .:-") for x in (shot, q))
        if len(shot) > 5:
            out[int(m.group(1))] = (shot[:220], " ".join(q.replace(",", " ").split()[:4])[:60])
    return out


def art_direct(scenes: list[dict[str, Any]], title: str, progress: Progress = lambda *_: None, batch: int = 8) -> int:
    """Preenche "prompt" e "query_en" das cenas que ainda nao tem. Devolve quantas ficaram prontas."""
    todo = [s for s in scenes if s.get("text") and not s.get("prompt")]
    if not todo:
        return 0
    system = ("You are the art director of a faceless YouTube channel. For each narration line you choose ONE concrete picture "
              "that shows what the line is about. Describe only things a camera can see: place, main object, light, mood. "
              "Prefer landscapes, buildings, objects, animals and distant silhouettes. Avoid close-up faces, hands, crowds, "
              "text, signs, letters, charts and screens. When a line only continues the previous one, stay with the same subject "
              "and place in a new angle. Every picture must differ from the others and fit the video topic.")
    done = 0
    topic = title or " ".join(s["text"] for s in todo)[:200]
    with local_ai.Writer(lambda v, m: progress(0.6 * v, m)) as ai:
        for k in range(0, len(todo), batch):
            part = todo[k:k + batch]
            progress(0.6 + 0.4 * k / len(todo), "Imaginando as figuras de cada cena...")
            rows = "\n".join(f"{i}. {s['text'][:240]}" for i, s in enumerate(part, 1))
            user = (f"Video topic: {topic}\n\nNarration (Portuguese):\n{rows}\n\n"
                    f"Answer in English with exactly {len(part)} lines, one per narration line, in this format:\n"
                    "number. <first three Portuguese words of that line> => picture description in 8 to 18 words | "
                    "2 or 3 word stock photo search\n"
                    "Never shift lines: the picture of line N must illustrate line N.")
            text = ai.ask(system, user, 60 * len(part) + 40, 0.5, lambda n, k=k, m=len(part): progress(
                0.6 + 0.4 * (k + m * min(1, n / (42 * m))) / len(todo), "Imaginando as figuras de cada cena..."))
            for i, (shot, q) in parse_shots(text).items():
                if 1 <= i <= len(part):
                    part[i - 1]["prompt"] = shot
                    if q:
                        part[i - 1]["query_en"] = q
                    done += 1
    return done


def picture_prompt(scene: dict[str, Any], style: str) -> str:
    base = scene.get("prompt") or scene.get("query_en") or scene.get("query") or scene.get("keyword") or "abstract background"
    return f"{base}, {STYLES.get(style, STYLES['cinema'])['prompt']}"
