"""Processo do motor de clonagem (roda no ambiente engines/clone, NAO importa o app).

Protocolo: o ClipForge manda um JSON por linha no stdin e le as respostas no stdout,
em linhas que comecam com "@@" (o resto do stdout/stderr e log das bibliotecas).

  {"op": "ping"}
  {"op": "load"}                                     -> baixa (1a vez) e carrega o modelo
  {"op": "tts", "sample": "...wav", "conds": "...pt", "chunks": ["..."], "out": "...wav",
   "lang": "pt", "exaggeration": 0.5, "cfg_weight": 0.5, "temperature": 0.8, "gap": 0.18}

Respostas: {"ok": true, ...} | {"ok": false, "error": "..."} | {"progress": 0.4, "message": "..."}
"""
from __future__ import annotations

import json
import os
import sys
import traceback
import wave

_out = sys.stdout
sys.stdout = sys.stderr  # prints das bibliotecas nao atrapalham o protocolo

MODEL = None


def say(obj: dict) -> None:
    _out.write("@@" + json.dumps(obj, ensure_ascii=False) + "\n")
    _out.flush()


def load():
    global MODEL
    if MODEL is None:
        import torch

        threads = int(os.getenv("CLIPFORGE_CLONE_THREADS") or os.getenv("CLIPFORGE_CPUS") or 0) or max(1, (os.cpu_count() or 4) - 1)
        torch.set_num_threads(threads)
        import perth

        if perth.PerthImplicitWatermarker is None:  # sem a marca-d'agua o motor nao roda
            raise RuntimeError("marca-d'agua (resemble-perth) indisponivel: reinstale o motor de clonagem")
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        say({"progress": 0.05, "message": "Carregando o modelo de voz (na 1a vez baixa ~3 GB)..."})
        MODEL = ChatterboxMultilingualTTS.from_pretrained(device="cpu")
    return MODEL


def tts(cmd: dict) -> dict:
    import numpy as np
    import torch
    from chatterbox.mtl_tts import Conditionals

    m = load()
    exag = float(cmd.get("exaggeration", 0.5))
    conds = cmd.get("conds")
    if conds and os.path.isfile(conds):
        m.conds = Conditionals.load(conds, map_location="cpu").to("cpu")
    else:
        say({"progress": 0.1, "message": "Analisando a amostra da sua voz..."})
        m.prepare_conditionals(cmd["sample"], exaggeration=exag)
        if conds:
            m.conds.save(conds)
    chunks = [c for c in cmd["chunks"] if c.strip()]
    gap = np.zeros(int(m.sr * float(cmd.get("gap", 0.18))), dtype=np.float32)
    parts = []
    for i, text in enumerate(chunks):
        say({"progress": 0.1 + 0.9 * i / max(1, len(chunks)), "message": f"Falando com a sua voz ({i + 1}/{len(chunks)})..."})
        with torch.inference_mode():
            wav = m.generate(text, language_id=cmd.get("lang", "pt"), exaggeration=exag,
                             cfg_weight=float(cmd.get("cfg_weight", 0.5)),
                             temperature=float(cmd.get("temperature", 0.8)))
        parts += [wav.squeeze(0).cpu().numpy().astype(np.float32), gap]
    audio = np.concatenate(parts) if parts else gap
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2")
    with wave.open(cmd["out"], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(m.sr)
        w.writeframes(pcm.tobytes())
    return {"ok": True, "out": cmd["out"], "sr": m.sr, "seconds": round(len(audio) / m.sr, 2)}


def main() -> None:
    say({"ok": True, "ready": True})
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
            op = cmd.get("op")
            if op == "ping":
                say({"ok": True})
            elif op == "load":
                load()
                say({"ok": True, "loaded": True})
            elif op == "tts":
                say(tts(cmd))
            elif op == "quit":
                break
            else:
                say({"ok": False, "error": f"operacao desconhecida: {op}"})
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            say({"ok": False, "error": f"{type(e).__name__}: {e}"})


if __name__ == "__main__":
    main()
