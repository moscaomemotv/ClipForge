"""Fila de jobs em background.

Um unico worker executa um job pesado por vez (transcricao e render competem
por CPU/GPU). O estado fica no SQLite, entao a UI so precisa consultar /api/jobs.
"""
from __future__ import annotations

import logging
import queue
import threading
import traceback
from typing import Any, Callable

from . import db

log = logging.getLogger("clipforge.worker")


class JobCanceled(Exception):
    pass


class JobContext:
    def __init__(self, job_id: str):
        self.job_id = job_id
        self._last = -1.0

    def progress(self, value: float, message: str | None = None) -> None:
        value = max(0.0, min(1.0, value))
        if db.get_job(self.job_id).get("status") == "canceled":  # type: ignore[union-attr]
            raise JobCanceled()
        if abs(value - self._last) < 0.005 and message is None:
            return
        self._last = value
        fields: dict[str, Any] = {"progress": round(value, 4)}
        if message is not None:
            fields["message"] = message
        db.update_job(self.job_id, **fields)

    def sub(self, start: float, end: float, prefix: str | None = None) -> "SubProgress":
        return SubProgress(self, start, end, prefix)


class SubProgress:
    """Mapeia 0..1 de uma etapa para uma faixa do progresso total."""

    def __init__(self, ctx: JobContext, start: float, end: float, prefix: str | None):
        self.ctx, self.start, self.end, self.prefix = ctx, start, end, prefix

    def __call__(self, value: float, message: str | None = None) -> None:
        msg = message if message is not None else self.prefix
        self.ctx.progress(self.start + (self.end - self.start) * value, msg)


Handler = Callable[[JobContext, dict[str, Any]], dict[str, Any]]
_handlers: dict[str, Handler] = {}
_queue: "queue.Queue[str]" = queue.Queue()
_thread: threading.Thread | None = None


def register(kind: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        _handlers[kind] = fn
        return fn

    return deco


def submit(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    if kind not in _handlers:
        raise ValueError(f"Tipo de job desconhecido: {kind}")
    job = db.create_job(kind, params)
    _queue.put(job["id"])
    return job


def cancel(job_id: str) -> None:
    job = db.get_job(job_id)
    if job and job["status"] in ("queued", "running"):
        db.update_job(job_id, status="canceled", message="Cancelado")


def _run() -> None:
    while True:
        job_id = _queue.get()
        job = db.get_job(job_id)
        if not job or job["status"] == "canceled":
            continue
        ctx = JobContext(job_id)
        db.update_job(job_id, status="running", message="Iniciando...")
        try:
            result = _handlers[job["kind"]](ctx, job["params"])
            db.update_job(job_id, status="done", progress=1.0, message="Concluido", result=result)
        except JobCanceled:
            db.update_job(job_id, status="canceled", message="Cancelado")
        except Exception as exc:  # noqa: BLE001
            log.error("Job %s falhou:\n%s", job_id, traceback.format_exc())
            db.update_job(job_id, status="error", error=str(exc) or exc.__class__.__name__,
                          message="Erro")


def start() -> None:
    global _thread
    if _thread is None:
        _thread = threading.Thread(target=_run, name="clipforge-worker", daemon=True)
        _thread.start()
