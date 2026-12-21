"""Cuidados extras quando o motor roda na nuvem (CLIPFORGE_CLOUD=1). No PC nada disto liga.

- CPU: o servidor tem dezenas de nucleos, mas o container so pode usar alguns. Sem limitar, FFmpeg,
  Whisper e Chrome abririam uma thread por nucleo do servidor e estourariam a memoria.
- Banco: o SQLite vivo fica no disco do container e uma copia consistente vai para o volume (/data)
  poucos segundos depois de cada mudanca. Escrever direto no volume poderia salvar um arquivo pela metade.
- Fila: enquanto ha job, chama o proprio endereco publico para a nuvem nao desligar no meio do render.
"""
from __future__ import annotations

import logging
import os
import shutil
import sqlite3
import threading
from pathlib import Path

import httpx

from . import config, db

log = logging.getLogger("clipforge.cloud")
BACKUP = config.DATA_DIR / "clipforge.db"
_stop = threading.Event()
_saved_version: tuple[int, int] | None = None
_save_lock = threading.Lock()


def limit_cpus(n: int) -> None:
    if n <= 0 or not hasattr(os, "sched_setaffinity"):
        return
    try:
        cpus = sorted(os.sched_getaffinity(0))
        os.sched_setaffinity(0, set(cpus[:n]))
    except OSError as e:
        log.warning("nao consegui limitar os nucleos: %s", e)


def restore_db() -> None:
    if config.DB_PATH == BACKUP:
        return
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if BACKUP.is_file() and not config.DB_PATH.exists():
        shutil.copyfile(BACKUP, config.DB_PATH)


def _version() -> tuple[int, int]:
    """Muda a cada escrita confirmada (o banco usa journal comum: tudo passa pelo arquivo)."""
    st = config.DB_PATH.stat()
    return st.st_mtime_ns, st.st_size


def save_db() -> bool:
    """Copia o banco para o volume se algo mudou. O replace e atomico: nunca fica meio arquivo."""
    global _saved_version
    if config.DB_PATH == BACKUP or not config.DB_PATH.is_file():
        return False
    with _save_lock:
        v = _version()
        if v == _saved_version:
            return False
        tmp = BACKUP.with_suffix(".tmp")
        tmp.unlink(missing_ok=True)
        src, dst = sqlite3.connect(config.DB_PATH, timeout=30), sqlite3.connect(tmp)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
        tmp.replace(BACKUP)
        _saved_version = v
        return True


def seed_templates(builtin: Path) -> None:
    """Templates do app + os criados pelo usuario moram juntos no volume; os do app acompanham a versao nova."""
    if builtin.resolve() == config.TEMPLATES_DIR:
        return
    for f in builtin.glob("*.json"):
        shutil.copyfile(f, config.TEMPLATES_DIR / f.name)


def _backup_loop() -> None:
    while not _stop.wait(4):
        try:
            save_db()
        except Exception as e:  # noqa: BLE001 - tenta de novo no proximo ciclo
            log.error("copia do banco falhou: %s", e)


def _keepalive_loop(url: str) -> None:
    while not _stop.wait(30):
        try:
            if db.fetchone("SELECT 1 AS x FROM jobs WHERE status IN ('queued','running') LIMIT 1"):
                httpx.get(f"{url}/api/ping", timeout=20)
        except Exception as e:  # noqa: BLE001
            log.warning("aviso de atividade falhou: %s", e)


def start() -> None:
    if not config.CLOUD:
        return
    limit_cpus(config.CPUS)
    restore_db()
    seed_templates(config.ROOT_DIR / "templates")
    _stop.clear()
    threading.Thread(target=_backup_loop, name="clipforge-backup", daemon=True).start()
    if config.SELF_URL:
        threading.Thread(target=_keepalive_loop, args=(config.SELF_URL,), name="clipforge-keepalive", daemon=True).start()


def stop() -> None:
    if config.CLOUD:
        _stop.set()
        save_db()
