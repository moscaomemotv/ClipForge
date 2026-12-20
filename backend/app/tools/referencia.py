"""Extrai frames de um video de referencia para clonar o estilo dele num template novo.

Uso (Windows):  scripts\\referencia.bat "C:\\caminho\\video.mp4"
Uso (direto):   uv run python -m app.tools.referencia video.mp4 [--fps 2] [--max 48]

Gera em data/referencias/<nome>/:
  - frame_0001.jpg ...   1 frame a cada 1/fps segundos (tipografia, cores, posicao)
  - cena_0001.jpg ...    frames nas trocas de cena (ritmo de cortes/zooms)
  - folha.jpg            folha de contato com todos os frames (manda essa pro Claude)
  - info.json            duracao, resolucao, fps e momentos das trocas de cena
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

from .. import config
from ..core import ffmpeg


def scene_times(src: Path, threshold: float = 0.3) -> list[float]:
    r = subprocess.run([config.FFMPEG, "-hide_banner", "-nostdin", "-i", str(src), "-an",
                        "-vf", f"select='gt(scene,{threshold})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return [round(float(m), 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]


def extract(src: Path, out: Path | None = None, fps: float = 1.0, max_frames: int = 48) -> dict:
    info = ffmpeg.probe(src)
    out = out or (config.DATA_DIR / "referencias" / ffmpeg.safe_name(src.stem))
    out.mkdir(parents=True, exist_ok=True)
    dur = float(info.get("duration") or 0)
    rate = min(fps, max_frames / dur) if dur > 0 else fps
    run = lambda *a: subprocess.run([config.FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *a], check=True)  # noqa: E731
    run("-i", str(src), "-vf", f"fps={rate:.4f},scale=540:-2", "-q:v", "3", str(out / "frame_%04d.jpg"))
    cuts = scene_times(src)
    for i, t in enumerate(cuts[:24], 1):
        run("-ss", f"{t + 0.15:.3f}", "-i", str(src), "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "3",
            str(out / f"cena_{i:04d}.jpg"))
    n = len(list(out.glob("frame_*.jpg")))
    cols = 6
    rows = max(1, -(-n // cols))
    run("-i", str(out / "frame_%04d.jpg"), "-vf", f"scale=240:-2,tile={cols}x{rows}:padding=6:color=0x111111",
        "-frames:v", "1", "-q:v", "3", str(out / "folha.jpg"))
    meta = {"source": str(src), "duration": dur, "width": info.get("width"), "height": info.get("height"),
            "fps": info.get("fps"), "frames_every_s": round(1 / rate, 2), "frames": n,
            "scene_changes": cuts, "avg_shot_s": round(dur / (len(cuts) + 1), 2) if dur else None}
    (out / "info.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**meta, "folder": str(out)}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video", type=Path)
    ap.add_argument("--fps", type=float, default=1.0, help="frames por segundo (padrao 1)")
    ap.add_argument("--max", type=int, default=48, help="maximo de frames (padrao 48)")
    a = ap.parse_args(argv)
    if not a.video.exists():
        sys.exit(f"Arquivo nao encontrado: {a.video}")
    r = extract(a.video, fps=a.fps, max_frames=a.max)
    print(f"Pronto: {r['frames']} frames, {len(r['scene_changes'])} trocas de cena (1 a cada {r['avg_shot_s']} s).")
    print(f"Pasta: {r['folder']}")
    print("Mande a folha.jpg (e alguns frame_*.jpg) para o Claude criar o template.")


if __name__ == "__main__":
    main()
