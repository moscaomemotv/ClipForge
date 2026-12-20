"""Cofre local: criptografa tokens (Supabase, YouTube, Meta, TikTok) antes de gravar no disco.

- Os tokens NUNCA vao para o navegador. O navegador so recebe um cookie httpOnly com um id de
  sessao aleatorio (o JavaScript da pagina nao consegue ler; o DevTools mostra o cookie, mas ele
  nao vale nada fora deste PC e expira).
- No banco local fica so o hash SHA-256 do id de sessao e os tokens cifrados com Fernet
  (AES-128-CBC + HMAC-SHA256). A chave vem de CLIPFORGE_SECRET_KEY ou de data/.secret_key.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from . import config

KEY_FILE = config.DATA_DIR / ".secret_key"


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    raw = config.SECRET_KEY.strip()
    if raw:
        # aceita uma chave Fernet pronta ou qualquer frase (derivada com SHA-256)
        try:
            return Fernet(raw.encode())
        except (ValueError, TypeError):
            return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest()))
    if KEY_FILE.exists():
        return Fernet(KEY_FILE.read_bytes().strip())
    key = Fernet.generate_key()
    KEY_FILE.write_bytes(key)
    try:
        os.chmod(KEY_FILE, 0o600)
    except OSError:  # Windows: a pasta do usuario ja e privada
        pass
    return Fernet(key)


def encrypt(data: dict[str, Any] | str) -> str:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)
    return _fernet().encrypt(payload.encode()).decode()


def decrypt(token: str | None) -> dict[str, Any]:
    if not token:
        return {}
    try:
        return json.loads(_fernet().decrypt(token.encode()).decode())
    except (InvalidToken, ValueError):
        return {}


def new_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def pkce_pair() -> tuple[str, str]:
    """(code_verifier, code_challenge S256) para OAuth com PKCE."""
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


class RateLimiter:
    """Limite simples em memoria (ex.: 5 pedidos de codigo SMS por minuto por IP)."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        import time

        now = time.time()
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        if len(hits) >= self.limit:
            self._hits[key] = hits
            return False
        hits.append(now)
        self._hits[key] = hits
        return True
