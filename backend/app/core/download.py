"""Download de videos do YouTube (e outros sites suportados) via yt-dlp."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

from ..config import CLOUD


def download(url: str, dest_dir: Path, on_progress: Callable[[float, str], None] | None = None) -> tuple[Path, str]:
    import yt_dlp

    dest_dir.mkdir(parents=True, exist_ok=True)

    def hook(d):
        if on_progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                on_progress(min(0.99, d.get("downloaded_bytes", 0) / total), "Baixando video...")

    opts = {
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/bv*[height<=1080]+ba/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest_dir / "download.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "progress_hooks": [hook],
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title") or "video"
    except yt_dlp.utils.DownloadError as e:
        m = str(e).lower()
        if CLOUD and ("not a bot" in m or "sign in to confirm" in m or "http error 403" in m or "http error 429" in m):
            raise RuntimeError("O YouTube bloqueou o download feito pela nuvem (ele barra servidores). "
                               "Baixe o video no seu aparelho e envie o arquivo aqui.") from e
        raise
    files = sorted(dest_dir.glob("download.*"), key=lambda p: p.stat().st_size, reverse=True)
    files = [f for f in files if f.suffix not in (".part", ".ytdl")]
    if not files:
        raise RuntimeError("O download terminou mas nenhum arquivo foi gerado.")
    return files[0], title
