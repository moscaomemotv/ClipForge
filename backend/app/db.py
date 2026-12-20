"""Persistencia simples em SQLite (jobs)."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from typing import Any

from .config import DB_PATH

_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock, _conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY,
                kind TEXT NOT NULL,
                status TEXT NOT NULL,
                progress REAL NOT NULL DEFAULT 0,
                message TEXT NOT NULL DEFAULT '',
                params TEXT NOT NULL DEFAULT '{}',
                result TEXT,
                error TEXT,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )"""
        )
        # Sessoes de login: so o hash do cookie + tokens do Supabase cifrados (ver security.py)
        c.execute(
            """CREATE TABLE IF NOT EXISTS sessions (
                id_hash TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                profile TEXT NOT NULL DEFAULT '{}',
                tokens TEXT NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL
            )"""
        )
        # Contas das redes vinculadas. tokens = JSON cifrado; o resto e so para exibir.
        c.execute(
            """CREATE TABLE IF NOT EXISTS social_accounts (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                platform TEXT NOT NULL,
                account_id TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                avatar TEXT,
                extra TEXT NOT NULL DEFAULT '{}',
                tokens TEXT NOT NULL,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                UNIQUE (owner, platform, account_id)
            )"""
        )
        # Chaves dos apps OAuth (Google/Meta/TikTok) cadastradas pela tela. secret = cifrado.
        c.execute(
            """CREATE TABLE IF NOT EXISTS oauth_apps (
                provider TEXT PRIMARY KEY,
                client_id TEXT NOT NULL,
                secret TEXT NOT NULL,
                updated_at REAL NOT NULL
            )"""
        )
        c.execute("DELETE FROM sessions WHERE expires_at < ?", (time.time(),))
        # Jobs que estavam rodando quando o app fechou nao vao terminar sozinhos.
        c.execute(
            "UPDATE jobs SET status='error', error='Interrompido (o app foi fechado)' "
            "WHERE status IN ('queued','running')"
        )


def _row(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    d = dict(r)
    d["params"] = json.loads(d["params"] or "{}")
    d["result"] = json.loads(d["result"]) if d["result"] else None
    return d


def create_job(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    now = time.time()
    job_id = uuid.uuid4().hex[:12]
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO jobs (id, kind, status, params, created_at, updated_at) VALUES (?,?,?,?,?,?)",
            (job_id, kind, "queued", json.dumps(params, ensure_ascii=False), now, now),
        )
    return get_job(job_id)  # type: ignore[return-value]


def update_job(job_id: str, **fields: Any) -> None:
    if not fields:
        return
    if "result" in fields and fields["result"] is not None:
        fields["result"] = json.dumps(fields["result"], ensure_ascii=False)
    fields["updated_at"] = time.time()
    cols = ", ".join(f"{k}=?" for k in fields)
    with _lock, _conn() as c:
        c.execute(f"UPDATE jobs SET {cols} WHERE id=?", (*fields.values(), job_id))


def get_job(job_id: str) -> dict[str, Any] | None:
    with _lock, _conn() as c:
        return _row(c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())


def list_jobs(limit: int = 50) -> list[dict[str, Any]]:
    with _lock, _conn() as c:
        rows = c.execute("SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [_row(r) for r in rows]  # type: ignore[misc]


# ------------------------------------------------------------------ sessoes e contas

def execute(sql: str, args: tuple = ()) -> None:
    with _lock, _conn() as c:
        c.execute(sql, args)


def fetchone(sql: str, args: tuple = ()) -> dict[str, Any] | None:
    with _lock, _conn() as c:
        r = c.execute(sql, args).fetchone()
    return dict(r) if r else None


def fetchall(sql: str, args: tuple = ()) -> list[dict[str, Any]]:
    with _lock, _conn() as c:
        return [dict(r) for r in c.execute(sql, args).fetchall()]
