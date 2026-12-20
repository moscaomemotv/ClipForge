"""Area Redes Sociais: gera um pacote de cortes verticais pronto para cada rede.

Reaproveita o modulo de Cortes (deteccao de momentos virais, reframe 9:16, legendas, templates)
e acrescenta, por rede: limites de duracao, legenda do post no tamanho certo e hashtags.
"""
from __future__ import annotations

import re
from typing import Any

from ...worker import JobContext, register
from ..clips import pipeline as clips
from ..youtube import thumbnail

NETWORKS: dict[str, dict[str, Any]] = {
    "tiktok": {"label": "TikTok", "max_dur": 600, "ideal": (21, 60), "caption_max": 2200, "hashtags": 4,
               "fixed_tags": ["fyp", "viral"], "tip": "Gancho nos 2 primeiros segundos; texto na tela ajuda o alcance."},
    "instagram": {"label": "Instagram Reels", "max_dur": 180, "ideal": (15, 60), "caption_max": 2200, "hashtags": 5,
                  "fixed_tags": ["reels"], "tip": "Até 3 min. Capa e legenda com chamada para salvar/compartilhar."},
    "youtube": {"label": "YouTube Shorts", "max_dur": 180, "ideal": (20, 59), "caption_max": 100, "hashtags": 3,
                "fixed_tags": ["shorts"], "tip": "Até 3 min. Título curto (até 100 caracteres) com #Shorts."},
    "facebook": {"label": "Facebook Reels", "max_dur": 90, "ideal": (15, 60), "caption_max": 2200, "hashtags": 3,
                 "fixed_tags": ["reels"], "tip": "Até 90 s para entrar como Reels."},
    "kwai": {"label": "Kwai", "max_dur": 120, "ideal": (15, 60), "caption_max": 300, "hashtags": 4,
             "fixed_tags": ["kwai"], "tip": "Sem API oficial: baixe o vídeo e poste pelo app."},
}

CTA = {"tiktok": "Segue pra parte 2 👀", "instagram": "Salva pra ver depois e manda pra quem precisa 🔥",
       "youtube": "", "facebook": "Comenta o que você achou 👇", "kwai": "Segue pra mais 🔥"}


def _tag(s: str) -> str:
    return "#" + re.sub(r"[^\wÀ-ú]", "", s.lower())


def post_for(network: str, clip: dict[str, Any], words: list[dict[str, Any]]) -> dict[str, Any]:
    n = NETWORKS[network]
    title = (clip.get("title") or "").strip() or " ".join(w["w"] for w in words[:8])
    kws = thumbnail.keywords(words, n["hashtags"])
    tags = list(dict.fromkeys([_tag(k) for k in kws] + [_tag(t) for t in n["fixed_tags"]]))
    if network == "youtube":
        text = f"{title[:100 - len(' #Shorts')]} #Shorts"
        return {"title": text[:100], "caption": " ".join(tags), "hashtags": tags}
    body = "\n\n".join(x for x in (title, CTA[network], " ".join(tags)) if x)
    return {"title": title[:100], "caption": body[:n["caption_max"]], "hashtags": tags}


@register("social_pack")
def job_social_pack(ctx: JobContext, p: dict[str, Any]) -> dict[str, Any]:
    nets = [n for n in (p.get("networks") or ["tiktok", "instagram", "youtube"]) if n in NETWORKS] or ["tiktok"]
    # a duracao maxima respeita a rede mais restritiva escolhida
    cap = min(NETWORKS[n]["max_dur"] for n in nets)
    params = {**p, "max_dur": min(float(p.get("max_dur", 60)), cap)}
    params["min_dur"] = min(float(p.get("min_dur", 20)), params["max_dur"] - 5)
    res = clips.job_clips(ctx, params)
    from ..captions import load_transcript
    from ...core.transcribe import words_in_range

    tr = load_transcript(res["media_id"]) or {"segments": []}
    for c in res["clips"]:
        words = words_in_range(tr, c["start"], c["end"]) if tr.get("segments") else []
        c["posts"] = {n: post_for(n, c, words) for n in nets}
        dur = c["end"] - c["start"]
        c["fits"] = {n: dur <= NETWORKS[n]["max_dur"] for n in nets}
    res["networks"] = nets
    return res


def public() -> dict[str, Any]:
    return {k: {kk: v[kk] for kk in ("label", "max_dur", "ideal", "tip")} for k, v in NETWORKS.items()}
