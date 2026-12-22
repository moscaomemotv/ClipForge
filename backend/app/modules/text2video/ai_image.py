"""Figuras por IA. O padrao e a IA local e gratis (core/local_ai.py: baixa uma vez e roda no computador).

Para usar outro gerador no lugar dela, escolha UM jeito no arquivo .env do ClipForge:

1) Stable Diffusion local (AUTOMATIC1111 / Forge / SD.Next com --api; roda em GPU AMD via DirectML/ZLUDA):
     CLIPFORGE_IMAGE_AI=a1111
     CLIPFORGE_IMAGE_AI_URL=http://127.0.0.1:7860

2) Qualquer API HTTP sua (gratis ou paga), que receba JSON {"prompt","negative_prompt","width","height"} e devolva
   a imagem (bytes PNG/JPG) ou JSON {"image": "<base64>"} / {"url": "https://..."}:
     CLIPFORGE_IMAGE_AI=http
     CLIPFORGE_IMAGE_AI_URL=https://minha-api/gerar
     CLIPFORGE_IMAGE_AI_KEY=...            (opcional, vai como "Authorization: Bearer ...")

3) Um modulo Python seu com a funcao generate(prompt, width, height, out_path) -> caminho ou None:
     CLIPFORGE_IMAGE_AI=plugin:meu_pacote.meu_modulo
"""
from __future__ import annotations

import base64
import importlib
import logging
import os
from pathlib import Path
from typing import Any, Callable

from ...core import local_ai

log = logging.getLogger("clipforge.t2v.ai")

NEGATIVE = "texto, letras, marca d'água, logo, deformado, borrado, baixa qualidade, text, watermark, blurry, lowres"
STYLE = "foto realista, cinematográfica, iluminação dramática, alta qualidade, 4k"


def _cfg() -> tuple[str, str, str]:
    return (os.getenv("CLIPFORGE_IMAGE_AI", "").strip(), os.getenv("CLIPFORGE_IMAGE_AI_URL", "").strip().rstrip("/"),
            os.getenv("CLIPFORGE_IMAGE_AI_KEY", "").strip())


def status() -> dict[str, Any]:
    kind, url, _ = _cfg()
    ok = bool(kind) and (kind.startswith("plugin:") or bool(url))
    if ok:
        return {"enabled": True, "kind": kind.split(":")[0], "local": None}
    st = local_ai.status()
    return {"enabled": st["image"]["problem"] is None, "kind": "local", "local": st}


def prompt_for(scene: dict[str, Any], theme: dict[str, Any] | None = None) -> str:
    base = scene.get("prompt") or scene.get("query_en") or scene.get("query") or scene.get("keyword") or ""
    text = scene.get("text") or ""
    return f"{base}. Cena: {text[:200]}. {STYLE}".strip(". ")


def _save_bytes(data: bytes, out: Path) -> Path | None:
    if len(data) < 1000:
        return None
    out.write_bytes(data)
    return out


def _a1111(url: str, prompt: str, w: int, h: int, out: Path) -> Path | None:
    import httpx

    # SD gosta de multiplos de 64 e ~1 megapixel; o render faz o "cover" para o tamanho final
    k = (1024 * 1024 / (w * h)) ** 0.5
    gw, gh = int(w * k) // 64 * 64, int(h * k) // 64 * 64
    r = httpx.post(f"{url}/sdapi/v1/txt2img", timeout=600,
                   json={"prompt": prompt, "negative_prompt": NEGATIVE, "width": gw, "height": gh, "steps": 25,
                         "cfg_scale": 6.5, "sampler_name": "DPM++ 2M"})
    r.raise_for_status()
    imgs = r.json().get("images") or []
    return _save_bytes(base64.b64decode(imgs[0].split(",", 1)[-1]), out) if imgs else None


def _http(url: str, key: str, prompt: str, w: int, h: int, out: Path) -> Path | None:
    import httpx

    headers = {"Authorization": f"Bearer {key}"} if key else {}
    r = httpx.post(url, timeout=600, headers=headers,
                   json={"prompt": prompt, "negative_prompt": NEGATIVE, "width": w, "height": h})
    r.raise_for_status()
    if r.headers.get("content-type", "").startswith("image/"):
        return _save_bytes(r.content, out)
    data = r.json()
    if data.get("image"):
        return _save_bytes(base64.b64decode(str(data["image"]).split(",", 1)[-1]), out)
    if str(data.get("url", "")).startswith("https://"):
        img = httpx.get(data["url"], timeout=120, follow_redirects=True)
        img.raise_for_status()
        return _save_bytes(img.content, out)
    return None


def generate(prompt: str, width: int, height: int, out: Path) -> Path | None:
    """Gera uma imagem. Devolve None se o conector estiver desligado ou falhar (o app usa outra fonte)."""
    kind, url, key = _cfg()
    if not kind:
        return None
    try:
        if kind.startswith("plugin:"):
            mod = importlib.import_module(kind.split(":", 1)[1])
            fn: Callable[..., Any] = getattr(mod, "generate")
            res = fn(prompt, width, height, out)
            return Path(res) if res and Path(res).is_file() else None
        if not url:
            return None
        if kind == "a1111":
            return _a1111(url, prompt, width, height, out)
        if kind == "http":
            return _http(url, key, prompt, width, height, out)
    except Exception as e:  # noqa: BLE001 - IA fora do ar nao derruba o video
        log.warning("imagem por IA falhou: %s", e)
    return None
