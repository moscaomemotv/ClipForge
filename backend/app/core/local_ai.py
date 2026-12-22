"""IA que roda no proprio computador, sem chave, sem conta e sem custo: escreve roteiros e desenha as figuras.

- Texto: Qwen3 4B Instruct (Apache 2.0) em int8 pelo CTranslate2, que o faster-whisper ja instala.
- Imagem: SD-Turbo (1 passo) pelo onnxruntime, que tambem ja vem instalado. Licenca Stability AI Community:
  uso comercial gratis para quem fatura menos de US$ 1 milhao por ano. "Powered by Stability AI".

Nada entra no instalador: cada modelo e baixado do Hugging Face no primeiro uso (versao fixa, conferida por SHA-256)
e fica guardado. So CPU, entao serve para AMD, Intel ou servidor. Um modelo de cada vez na memoria.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import threading
from pathlib import Path
from typing import Any, Callable, Iterable

import numpy as np

from .. import config
from . import parakeet

log = logging.getLogger("clipforge.ia")
Progress = Callable[[float, str], None]

SPECS: dict[str, dict[str, Any]] = {
    "text": {
        "name": "roteiro", "dir": "qwen3-4b", "repo": "jncraton/Qwen3-4B-Instruct-2507-ct2-int8",
        "rev": "ab26c167dd687295980bbfc9f6b696f455b794c4", "ram": 7.0,
        "files": {
            "config.json": (147, "3361b85af004d8990d67a351aded9c60c3ef30bcd386a809b0c1dd80f93198ef"),
            "vocabulary.json": (3861154, "bc2e9b64c2cacad6982f9fe1a13f947e145889d19119ad0ccd3f72e809cedd10"),
            "tokenizer.json": (11422654, "aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4"),
            "model.bin": (4027735607, "4307805dc2a0f2b7a10e2d514e4627db153924ad2d4a808dc9a3ea593c1d2083"),
        }},
    "image": {
        "name": "figuras", "dir": "sd-turbo", "repo": "Heliosoph/sd-turbo-onnx",
        "rev": "af9b98d8953bf466253d7c6f4d3b1ab776bffcd9", "ram": 7.0,
        "files": {
            "tokenizer/vocab.json": (1109372, "fd67774a869730a6b27bf53d3e434e72054f2a825873c7af3bece183bb1f791e"),
            "tokenizer/merges.txt": (573514, "0bc7695944744789d6fd6d0ab754bcbbb9e36f1c182df0a006d619ce70a1e052"),
            "text_encoder/model.onnx": (1361986798, "e49863578baba1f9b857034116a30c8cd32b37dc0c4d99d932405246fa7515bc"),
            "unet/model.onnx": (1086817, "64c6b49cc69c9292dfe4fdff32afcdc6378190987067fd7169965b769cbc0b68"),
            "unet/model.onnx_data": (3463659136, "1d3d73d9f437ebb06096a095aa3edbd10d17b842292c54054c020496417a5a11"),
            "vae_decoder/model.onnx": (198078154, "5dbef2f9f1505d4cd9cfc29439e5fe421633331e25eb9c169b1f48ece3d87f72"),
        }},
}


NOTICE = ("This Stability AI Model is licensed under the Stability AI Community License, Copyright (c) Stability AI Ltd. "
          "All Rights Reserved.\nPowered by Stability AI\nhttps://stability.ai/community-license-agreement\n")


class LocalAIError(RuntimeError):
    pass


def model_dir(kind: str) -> Path:
    return config.LOCAL_AI_DIR / SPECS[kind]["dir"]


def size_gb(kind: str) -> float:
    return round(sum(s for s, _ in SPECS[kind]["files"].values()) / 1e9, 1)


def installed(kind: str) -> bool:
    d = model_dir(kind)
    try:
        return all((d / f).stat().st_size == s for f, (s, _) in SPECS[kind]["files"].items())
    except OSError:
        return False


def total_ram_gb() -> float:
    try:
        if os.name == "nt":
            import ctypes

            class Mem(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                    [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tp", "ap", "tv", "av", "ae")]

            m = Mem()
            m.length = ctypes.sizeof(m)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))  # type: ignore[attr-defined]
            return m.total / 1024 ** 3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3
    except Exception:  # noqa: BLE001 - sem como medir: deixa tentar
        return 16.0


def problem(kind: str) -> str | None:
    """Motivo para esta maquina nao rodar a IA (None = pode)."""
    if not config.LOCAL_AI:
        return "A IA local está desligada (CLIPFORGE_LOCAL_AI=off)."
    ram = total_ram_gb()
    if ram < SPECS[kind]["ram"]:
        return f"A IA de {SPECS[kind]['name']} precisa de 8 GB de memória e este computador tem {ram:.0f} GB."
    if not installed(kind):
        have = sum(f.stat().st_size for f in model_dir(kind).rglob("*") if f.is_file()) if model_dir(kind).is_dir() else 0
        base = next(p for p in (config.LOCAL_AI_DIR, *config.LOCAL_AI_DIR.parents) if p.exists())
        if shutil.disk_usage(base).free + have < (size_gb(kind) + 1.5) * 1e9:
            return f"Falta espaço em disco: a IA de {SPECS[kind]['name']} ocupa {size_gb(kind)} GB."
    return None


def status() -> dict[str, Any]:
    return {k: {"installed": installed(k), "problem": problem(k), "size_gb": size_gb(k)} for k in SPECS}


# ------------------------------------------------------------------ download

def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()


def ensure(kind: str, progress: Progress = lambda *_: None) -> Path:
    """Baixa o que falta. Continua de onde parou se a internet cair ou o app fechar."""
    import httpx

    spec, d = SPECS[kind], model_dir(kind)
    if installed(kind):
        return d
    why = problem(kind)
    if why:
        raise LocalAIError(why)
    total = sum(s for s, _ in spec["files"].values())
    done = 0
    for name, (size, sha) in spec["files"].items():
        out = d / name
        if out.is_file() and out.stat().st_size == size:
            done += size
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        part = out.with_name(out.name + ".part")
        url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['rev']}/{name}"
        for attempt in range(5):
            have = part.stat().st_size if part.exists() else 0
            if have > size:
                part.unlink()
                have = 0
            if have == size:
                break
            try:
                with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(30, read=60),
                                  headers={"Range": f"bytes={have}-"} if have else {}) as r:
                    r.raise_for_status()
                    if have and r.status_code != 206:
                        have = 0
                    with part.open("ab" if have else "wb") as f:
                        for b in r.iter_bytes(1 << 20):
                            f.write(b)
                            have += len(b)
                            progress((done + have) / total, f"Baixando a IA de {spec['name']} (só na primeira vez): "
                                     f"{(done + have) / 1e9:.1f} de {total / 1e9:.1f} GB")
            except httpx.HTTPError as e:
                log.warning("download de %s: %s (tentativa %s)", name, e, attempt + 1)
                if attempt == 4:
                    raise LocalAIError(f"Não consegui baixar a IA de {spec['name']}. Confira a internet e tente de novo: "
                                       "o download continua de onde parou.") from e
        progress((done + size) / total, f"Conferindo a IA de {spec['name']}...")
        if part.stat().st_size != size or _sha256(part) != sha:
            part.unlink(missing_ok=True)
            raise LocalAIError(f"O download da IA de {spec['name']} veio com defeito. Tente de novo.")
        part.replace(out)
        done += size
    if kind == "image":
        (d / "NOTICE.txt").write_text(NOTICE, encoding="utf-8")
    return d


# ------------------------------------------------------------------ texto

_lock = threading.Lock()       # um modelo de cada vez: juntos passariam de 10 GB de memoria


class Writer:
    """Modelo de texto carregado. Use com `with`: a memoria e liberada no fim."""

    def __init__(self, progress: Progress = lambda *_: None):
        self._progress = progress

    def __enter__(self) -> "Writer":
        parakeet.unload()
        d = ensure("text", self._progress)
        _lock.acquire()
        try:
            import ctranslate2
            from tokenizers import Tokenizer

            self.gen = ctranslate2.Generator(str(d), device="cpu", compute_type="int8", intra_threads=config.CPUS)
            self.tok = Tokenizer.from_file(str(d / "tokenizer.json"))
        except Exception as e:
            _lock.release()
            raise LocalAIError(f"Não consegui abrir a IA de roteiro: {e}") from e
        return self

    def __exit__(self, *_: Any) -> None:
        self.gen.unload_model()
        del self.gen
        _lock.release()

    def ask(self, system: str, user: str, max_tokens: int = 700, temperature: float = 0.7,
            on_token: Callable[[int], None] | None = None) -> str:
        # o texto da pessoa nao pode abrir ou fechar turnos da conversa
        system, user = (re.sub(r"<\|[^|>]*\|>", " ", t) for t in (system, user))
        prompt = (f"<|im_start|>system\n{system}<|im_end|>\n<|im_start|>user\n{user}<|im_end|>\n<|im_start|>assistant\n")
        ids: list[int] = []
        for step in self.gen.generate_tokens(self.tok.encode(prompt, add_special_tokens=False).tokens,
                                             max_length=max_tokens, sampling_temperature=temperature, sampling_topk=40,
                                             sampling_topp=0.9, end_token=["<|im_end|>", "<|endoftext|>"]):
            ids.append(step.token_id)
            if on_token and len(ids) % 8 == 0:
                on_token(len(ids))
        return self.tok.decode(ids).strip()


# ------------------------------------------------------------------ imagem

def _clip_tokenizer(d: Path):
    from tokenizers import Regex, Tokenizer, models, normalizers, pre_tokenizers

    t = Tokenizer(models.BPE.from_file(str(d / "tokenizer/vocab.json"), str(d / "tokenizer/merges.txt"),
                                       unk_token="<|endoftext|>", continuing_subword_prefix="", end_of_word_suffix="</w>"))
    t.normalizer = normalizers.Sequence([normalizers.NFC(), normalizers.Replace(Regex(r"\s+"), " "), normalizers.Lowercase()])
    t.pre_tokenizer = pre_tokenizers.Sequence([
        pre_tokenizers.Split(Regex(r"'s|'t|'re|'ve|'m|'ll|'d|[\p{L}]+|[\p{N}]|[^\s\p{L}\p{N}]+"), "removed", invert=True),
        pre_tokenizers.ByteLevel(add_prefix_space=False)])
    return t


def draw(jobs: Iterable[tuple[str, Path, int]], vertical: bool, progress: Progress = lambda *_: None) -> list[Path]:
    """Desenha varias figuras: jobs = (prompt em ingles, arquivo de saida, semente).

    Cada parte do modelo processa todas as figuras e sai da memoria antes da proxima, para caber em 8 GB.
    """
    from PIL import Image

    jobs = list(jobs)
    if not jobs:
        return []
    fresh = not installed("image")
    d = ensure("image", lambda v, m: progress(0.5 * v, m))
    lo = 0.5 if fresh else 0.0                      # com download, ele ocupa a primeira metade da barra

    parakeet.unload()

    def step(v: float, msg: str) -> None:
        progress(lo + (1 - lo) * v, msg)

    w, h = (512, 768) if vertical else (768, 512)
    with _lock:
        import onnxruntime as ort

        so = ort.SessionOptions()
        so.intra_op_num_threads = config.CPUS
        so.log_severity_level = 3
        so.enable_cpu_mem_arena = False                                    # -30% de memoria
        so.add_session_config_entry("session.disable_prepacking", "1")     # pesos ficam so no disco (mmap)

        def session(name: str):
            try:
                return ort.InferenceSession(str(d / name / "model.onnx"), so, providers=["CPUExecutionProvider"])
            except Exception as e:  # noqa: BLE001
                raise LocalAIError(f"Não consegui abrir a IA de figuras: {e}") from e

        step(0.0, "Abrindo a IA de figuras...")
        tok = _clip_tokenizer(d)
        s = session("text_encoder")
        embs = []
        for prompt, _, _ in jobs:
            ids = [49406, *tok.encode(prompt).ids[:75], 49407]
            embs.append(s.run(None, {"input_ids": np.array([ids + [0] * (77 - len(ids))], np.int64)})[0])
        del s
        # agenda do SD-Turbo com 1 passo (t = 999): x0 = x - sigma * ruido previsto
        acp = np.cumprod(1 - np.linspace(0.00085 ** 0.5, 0.012 ** 0.5, 1000) ** 2)[-1]
        sigma = float(((1 - acp) / acp) ** 0.5)
        s = session("unet")
        lats = []
        for i, ((_, _, seed), emb) in enumerate(zip(jobs, embs)):
            step(0.02 + 0.4 * i / len(jobs), f"Desenhando a figura {i + 1} de {len(jobs)}...")
            z = np.random.default_rng(seed).standard_normal((1, 4, h // 8, w // 8)).astype(np.float32)
            eps = s.run(None, {"sample": z, "timestep": np.array(999, np.float32), "encoder_hidden_states": emb})[0]
            lats.append((z * (sigma ** 2 + 1) ** 0.5 - sigma * eps).astype(np.float32) / 0.18215)
        del s
        s = session("vae_decoder")
        name = s.get_inputs()[0].name
        for i, ((_, out, _), lat) in enumerate(zip(jobs, lats)):
            step(0.42 + 0.58 * i / len(jobs), f"Finalizando a figura {i + 1} de {len(jobs)}...")
            px = s.run(None, {name: lat})[0][0].transpose(1, 2, 0)
            out.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(((px / 2 + 0.5).clip(0, 1) * 255).astype(np.uint8)).save(out, quality=94)
        del s
    return [out for _, out, _ in jobs]
