"""Login com Supabase Auth (Google, Apple, telefone por SMS e codigo por e-mail).

Todo o fluxo passa pelo backend (o motor no seu PC):
  1. /auth/login/google  -> gera PKCE, guarda o verifier num cookie httpOnly e manda para o Supabase
  2. Supabase/Google     -> voltam em /auth/callback?code=...
  3. o backend troca o codigo pela sessao, guarda os tokens CIFRADOS no SQLite e devolve ao
     navegador so um cookie httpOnly "cf_session" (id aleatorio; o banco guarda apenas o hash).

Assim o access/refresh token do Supabase nunca fica no localStorage nem aparece para o JavaScript.
Se CLIPFORGE_SUPABASE_URL/ANON_KEY nao estiverem no .env, o login fica desligado e o app
funciona como antes (modo local, sem conta).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.responses import Response

from . import config, db, security

log = logging.getLogger("clipforge.auth")
router = APIRouter(prefix="/auth", tags=["auth"])

COOKIE = "cf_session"
PKCE_COOKIE = "cf_pkce"
# Entrar no ClipForge (so criar/abrir a conta). Facebook cobre o Instagram (mesma conta Meta);
# TikTok entra como provedor OAuth personalizado do Supabase ("custom:tiktok"). Kwai nao tem login publico.
OAUTH_PROVIDERS = {"google": "google", "apple": "apple", "facebook": "facebook", "x": "x",
                   "tiktok": "custom:tiktok"}
_settings_cache: dict[str, Any] = {"t": 0.0, "data": None}
_otp_limit = security.RateLimiter(5, 60)
_verify_limit = security.RateLimiter(10, 300)
_password_limit = security.RateLimiter(8, 300)
_PHONE = re.compile(r"^\+[1-9]\d{7,14}$")
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")


class AuthError(RuntimeError):
    pass


# ------------------------------------------------------------------ Supabase (REST do GoTrue)

def _sb(method: str, path: str, *, json_body: Any = None, token: str | None = None,
        params: dict[str, str] | None = None) -> dict[str, Any]:
    if not config.AUTH_ENABLED:
        raise AuthError("Login desligado (configure o Supabase no .env)")
    headers = {"apikey": config.SUPABASE_ANON_KEY}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        r = httpx.request(method, f"{config.SUPABASE_URL}/auth/v1{path}", headers=headers,
                          json=json_body, params=params, timeout=20)
    except httpx.HTTPError as e:
        raise AuthError(f"Sem conexao com o Supabase: {e}") from e
    data: dict[str, Any] = {}
    if r.content:
        try:
            data = r.json()
        except ValueError:
            data = {}
    if r.status_code >= 400:
        msg = data.get("msg") or data.get("error_description") or data.get("message") or data.get("error") \
            or f"Erro {r.status_code}"
        raise AuthError(_translate(str(msg)))
    return data


def _translate(msg: str) -> str:
    m = msg.lower()
    if "invalid login credentials" in m or "invalid_credentials" in m:
        return "E-mail ou senha incorretos. Se ainda nao criou uma senha, entre com o link por e-mail."
    if "email not confirmed" in m:
        return "Confirme seu e-mail primeiro: entre uma vez com o link por e-mail."
    if "should be different" in m:
        return "Essa ja e a sua senha. Escolha outra."
    if "password" in m and ("least" in m or "weak" in m):
        return "Senha fraca. Use pelo menos 8 caracteres."
    if "expired" in m or "invalid" in m and "otp" in m or "token has expired" in m:
        return "Codigo invalido ou expirado. Peca um novo."
    if "rate limit" in m or "security purposes" in m:
        return "Muitas tentativas. Espere um minuto e tente de novo."
    if "provider is not enabled" in m or "unsupported provider" in m:
        return "Esse tipo de login ainda nao foi ativado no Supabase."
    if "phone" in m and ("provider" in m or "sms" in m) and "disabled" in m:
        return "Login por telefone ainda nao foi ativado no Supabase (precisa de um provedor de SMS)."
    return msg


def provider_settings() -> dict[str, bool]:
    """Quais logins estao ativos no Supabase (endpoint publico /settings, cache de 5 min)."""
    if not config.AUTH_ENABLED:
        return {}
    now = time.time()
    if _settings_cache["data"] is None or now - _settings_cache["t"] > 300:
        try:
            ext = _sb("GET", "/settings").get("external", {})
            data = {k: bool(ext.get(k)) for k in ("google", "apple", "facebook", "phone", "email")}
            data["x"] = bool(ext.get("x") or ext.get("twitter"))
            # provedores personalizados nem sempre aparecem em /settings: deixa o botao ativo
            data["tiktok"] = bool(ext.get("custom:tiktok", True))
            _settings_cache["data"] = data
        except AuthError as e:
            log.warning("Nao consegui ler /settings do Supabase: %s", e)
            _settings_cache["data"] = {k: True for k in ("google", "apple", "facebook", "x", "tiktok", "phone", "email")}
        _settings_cache["t"] = now
    return dict(_settings_cache["data"])


# ------------------------------------------------------------------ sessoes locais

def email_verified(user: dict[str, Any]) -> bool:
    """E-mail confirmado pelo Supabase (codigo/link) ou declarado verificado pelo provedor OAuth."""
    email = (user.get("email") or "").lower()
    if not email:
        return False
    if user.get("email_confirmed_at"):
        return True
    for ident in user.get("identities") or []:
        d = ident.get("identity_data") or {}
        if (d.get("email") or "").lower() == email and d.get("email_verified") is True:
            return True
    return False


def role_for(user: dict[str, Any]) -> str:
    email = (user.get("email") or "").lower()
    listed = email in config.ADMIN_EMAILS or hashlib.sha256(email.encode()).hexdigest() in config.ADMIN_EMAILS_SHA256
    return "admin" if email and listed and email_verified(user) else "user"


def can_enter(user: dict[str, Any]) -> bool:
    """No PC qualquer conta entra. Na nuvem, so o dono e os e-mails liberados (o credito gratis e um so)."""
    if not config.CLOUD or role_for(user) == "admin":
        return True
    return (user.get("email") or "").lower() in config.ALLOWED_EMAILS and email_verified(user)


# O que cada papel pode usar. "user" = usuario comum; os limites ficam aqui para ajustar depois.
ROLE_FEATURES: dict[str, dict[str, Any]] = {
    "admin": {"modules": "all", "max_clips": 20, "publish": True, "admin_panel": True},
    "user": {"modules": "all", "max_clips": int(os.getenv("CLIPFORGE_USER_MAX_CLIPS", "20")), "publish": True,
             "admin_panel": False},
}


def _profile(user: dict[str, Any]) -> dict[str, Any]:
    md = user.get("user_metadata") or {}
    role = role_for(user)
    return {
        "role": role,
        "features": ROLE_FEATURES[role],
        "id": user.get("id"),
        "email": user.get("email") or None,
        "phone": user.get("phone") or None,
        "name": md.get("full_name") or md.get("name") or user.get("email") or user.get("phone") or "Usuario",
        "avatar": md.get("avatar_url") or md.get("picture"),
        "provider": (user.get("app_metadata") or {}).get("provider"),
    }


def _store_session(data: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    user = data.get("user") or {}
    if not user.get("id") or not data.get("access_token"):
        raise AuthError("Resposta de login incompleta")
    if not can_enter(user):
        raise AuthError("Esta conta ainda nao tem acesso a nuvem do ClipForge. Peca ao dono para liberar seu e-mail.")
    raw = security.new_token()
    prof = _profile(user)
    tokens = {"access_token": data["access_token"], "refresh_token": data.get("refresh_token"),
              "expires_at": time.time() + float(data.get("expires_in") or 3600)}
    now = time.time()
    db.execute("INSERT INTO sessions (id_hash, user_id, profile, tokens, created_at, expires_at) VALUES (?,?,?,?,?,?)",
               (security.hash_token(raw), prof["id"], json.dumps(prof, ensure_ascii=False),
                security.encrypt(tokens), now, now + config.SESSION_DAYS * 86400))
    return raw, prof


def _session_row(request: Request) -> dict[str, Any] | None:
    raw = request.cookies.get(COOKIE)
    if not raw or len(raw) > 200:
        return None
    row = db.fetchone("SELECT * FROM sessions WHERE id_hash=?", (security.hash_token(raw),))
    if not row or row["expires_at"] < time.time():
        return None
    return row


def current_user(request: Request) -> dict[str, Any] | None:
    cached = getattr(request.state, "user", None)
    if cached is not None:
        return cached or None
    row = _session_row(request)
    user = json.loads(row["profile"]) if row else None
    request.state.user = user or {}
    return user


def owner(request: Request) -> str:
    """Dono dos dados locais (contas vinculadas): o usuario logado ou "local" sem login."""
    u = current_user(request) if config.AUTH_ENABLED else None
    return u["id"] if u else "local"


def access_token(request: Request) -> str:
    """Access token do Supabase (renovado se preciso) para falar com o banco em nome do usuario."""
    row = _session_row(request)
    if not row:
        raise HTTPException(401, "Entre na sua conta")
    tok = security.decrypt(row["tokens"])
    if tok.get("expires_at", 0) - 60 > time.time():
        return tok["access_token"]
    try:
        data = _sb("POST", "/token", params={"grant_type": "refresh_token"},
                   json_body={"refresh_token": tok.get("refresh_token")})
    except AuthError as e:
        db.execute("DELETE FROM sessions WHERE id_hash=?", (row["id_hash"],))
        raise HTTPException(401, "Sua sessao expirou. Entre de novo.") from e
    tok = {"access_token": data["access_token"], "refresh_token": data.get("refresh_token") or tok.get("refresh_token"),
           "expires_at": time.time() + float(data.get("expires_in") or 3600)}
    db.execute("UPDATE sessions SET tokens=? WHERE id_hash=?", (security.encrypt(tok), row["id_hash"]))
    return tok["access_token"]


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}


def _set_session_cookie(resp: Response, request: Request, raw: str) -> None:
    """No PC (127.0.0.1) o cookie vai com SameSite=None; Secure, para o site fixo da Vercel tambem
    conseguir usar o motor ja logado (o navegador aceita Secure em 127.0.0.1). Pela rede (celular, http)
    o Secure seria recusado, entao la fica Lax."""
    loopback = (request.url.hostname or "") in LOOPBACK_HOSTS
    resp.set_cookie(COOKIE, raw, max_age=config.SESSION_DAYS * 86400, httponly=True,
                    samesite="none" if loopback else "lax",
                    secure=loopback or _is_https(request), path="/")


def _is_https(request: Request) -> bool:
    """Atras do proxy da nuvem o motor recebe http, mas o navegador esta em https."""
    return request.url.scheme == "https" or config.PUBLIC_URL.startswith("https://")


def base_url(request: Request) -> str:
    return config.PUBLIC_URL or str(request.base_url).rstrip("/")


def _safe_next(nxt: str | None) -> str:
    """So caminhos internos (evita redirecionamento aberto para outro site)."""
    if nxt and nxt.startswith("/") and not nxt.startswith("//") and "\\" not in nxt:
        return nxt
    return "/"


# ------------------------------------------------------------------ rotas

@router.get("/config")
def auth_config(request: Request) -> JSONResponse:
    user = current_user(request) if config.AUTH_ENABLED else None
    resp = JSONResponse({"enabled": config.AUTH_ENABLED, "providers": provider_settings(), "user": user,
                         "cloud": config.CLOUD})
    origin = request.headers.get("origin")
    if user and not origin:
        # renova o cookie (e o converte para SameSite=None em sessoes antigas) quando o app abre no PC
        _set_session_cookie(resp, request, request.cookies.get(COOKIE, ""))
    return resp


@router.get("/me")
def me(request: Request) -> dict[str, Any]:
    if not config.AUTH_ENABLED:
        return {"enabled": False, "user": None}
    u = current_user(request)
    if not u:
        raise HTTPException(401, "Nao autenticado")
    return {"enabled": True, "user": u}


@router.get("/login/{provider}")
def login(provider: str, request: Request, next: str | None = None) -> Response:  # noqa: A002
    if provider not in OAUTH_PROVIDERS:
        raise HTTPException(404, "Provedor desconhecido")
    if not config.AUTH_ENABLED:
        raise HTTPException(400, "Login desligado")
    verifier, challenge = security.pkce_pair()
    q = urlencode({"provider": OAUTH_PROVIDERS[provider], "redirect_to": f"{base_url(request)}/auth/callback",
                   "code_challenge": challenge, "code_challenge_method": "s256"})
    resp = RedirectResponse(f"{config.SUPABASE_URL}/auth/v1/authorize?{q}", status_code=302)
    payload = json.dumps({"v": verifier, "n": _safe_next(next)})
    resp.set_cookie(PKCE_COOKIE, security.encrypt(payload), max_age=600, httponly=True, samesite="lax",
                    secure=_is_https(request), path="/auth")
    return resp


@router.get("/callback")
def callback(request: Request, code: str | None = None, error_description: str | None = None,
             error: str | None = None) -> Response:
    def fail(msg: str) -> Response:
        r = RedirectResponse("/?" + urlencode({"auth_error": msg[:200]}) + "#login", status_code=303)
        r.delete_cookie(PKCE_COOKIE, path="/auth")
        return r

    if error or error_description:
        return fail(_translate(error_description or error or "Login cancelado"))
    if not code:
        return fail("Login sem codigo de retorno")
    pk = security.decrypt(request.cookies.get(PKCE_COOKIE))   # {"v": verifier, "n": next}
    verifier = pk.get("v")
    if not verifier:
        return fail("O login demorou demais ou foi aberto em outro navegador. Tente de novo.")
    try:
        data = _sb("POST", "/token", params={"grant_type": "pkce"},
                   json_body={"auth_code": code, "code_verifier": verifier})
        raw, _ = _store_session(data)
    except AuthError as e:
        return fail(str(e))
    resp = RedirectResponse(_safe_next(pk.get("n")), status_code=303)
    resp.delete_cookie(PKCE_COOKIE, path="/auth")
    _set_session_cookie(resp, request, raw)
    return resp


class OtpReq(BaseModel):
    phone: str | None = None
    email: str | None = None


class VerifyReq(OtpReq):
    code: str


def _target(body: OtpReq) -> tuple[str, str]:
    if body.phone:
        phone = re.sub(r"[\s()\-.]", "", body.phone)
        if not phone.startswith("+"):
            phone = "+55" + phone.lstrip("0")   # padrao Brasil
        if not _PHONE.match(phone):
            raise HTTPException(400, "Telefone invalido. Use DDD + numero, ex.: 11 91234-5678")
        return "phone", phone
    if body.email and _EMAIL.match(body.email.strip()):
        return "email", body.email.strip().lower()
    raise HTTPException(400, "Informe um telefone ou e-mail valido")


@router.post("/otp")
def send_otp(body: OtpReq, request: Request, next: str | None = None) -> JSONResponse:  # noqa: A002
    """Envia o codigo (SMS) ou o e-mail de entrada.

    No e-mail vai o link padrao do Supabase (o plano gratis nao deixa editar o template para mostrar
    o codigo). O link e PKCE: volta em /auth/callback?code=... e so vira sessao neste navegador,
    porque o verificador fica num cookie httpOnly cifrado. Se o template tiver {{ .Token }}, o
    codigo digitado tambem funciona (/auth/verify)."""
    kind, value = _target(body)
    ip = request.client.host if request.client else "?"
    if not _otp_limit.allow(f"{ip}:{value}"):
        raise HTTPException(429, "Muitos pedidos de codigo. Espere um minuto.")
    payload: dict[str, Any] = {kind: value, "create_user": True}
    verifier = None
    if kind == "email":
        verifier, challenge = security.pkce_pair()
        payload.update({"code_challenge": challenge, "code_challenge_method": "s256"})
    try:
        _sb("POST", "/otp", json_body=payload,
            params={"redirect_to": f"{base_url(request)}/auth/callback"} if verifier else None)
    except AuthError as e:
        raise HTTPException(400, str(e)) from e
    resp = JSONResponse({"ok": True, "sent_to": value, "link": bool(verifier)})
    if verifier:
        resp.set_cookie(PKCE_COOKIE, security.encrypt(json.dumps({"v": verifier, "n": _safe_next(next)})),
                        max_age=3600, httponly=True, samesite="lax", secure=_is_https(request),
                        path="/auth")
    return resp


@router.post("/verify")
def verify_otp(body: VerifyReq, request: Request) -> JSONResponse:
    kind, value = _target(body)
    code = re.sub(r"\D", "", body.code)
    ip = request.client.host if request.client else "?"
    if not _verify_limit.allow(f"{ip}:{value}"):
        raise HTTPException(429, "Muitas tentativas. Espere alguns minutos.")
    if not 4 <= len(code) <= 10:
        raise HTTPException(400, "Codigo invalido")
    try:
        data = _sb("POST", "/verify", json_body={"type": "sms" if kind == "phone" else "email",
                                                  kind: value, "token": code})
        raw, prof = _store_session(data)
    except AuthError as e:
        raise HTTPException(400, str(e)) from e
    resp = JSONResponse({"ok": True, "user": prof})
    _set_session_cookie(resp, request, raw)
    return resp


class PasswordReq(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(min_length=1, max_length=200)


@router.post("/password")
def password_login(body: PasswordReq, request: Request) -> JSONResponse:
    """Entrar com e-mail e senha: nao depende de esperar e-mail."""
    _, email = _target(OtpReq(email=body.email))
    if not _password_limit.allow(email):
        raise HTTPException(429, "Muitas tentativas. Espere alguns minutos.")
    try:
        data = _sb("POST", "/token", params={"grant_type": "password"},
                   json_body={"email": email, "password": body.password})
        raw, prof = _store_session(data)
    except AuthError as e:
        raise HTTPException(400, str(e)) from e
    resp = JSONResponse({"ok": True, "user": prof})
    _set_session_cookie(resp, request, raw)
    return resp


class NewPasswordReq(BaseModel):
    password: str = Field(min_length=8, max_length=72)


@router.put("/password")
def set_password(body: NewPasswordReq, request: Request) -> dict[str, bool]:
    """Cria ou troca a senha de quem ja entrou."""
    if not config.AUTH_ENABLED:
        raise HTTPException(400, "Login desligado")
    token = access_token(request)
    try:
        _sb("PUT", "/user", token=token, json_body={"password": body.password})
    except AuthError as e:
        raise HTTPException(400, str(e)) from e
    return {"ok": True}


@router.post("/logout")
def logout(request: Request) -> JSONResponse:
    row = _session_row(request)
    if row:
        tok = security.decrypt(row["tokens"])
        try:
            _sb("POST", "/logout", token=tok.get("access_token"), params={"scope": "local"})
        except AuthError:
            pass
        db.execute("DELETE FROM sessions WHERE id_hash=?", (row["id_hash"],))
    resp = JSONResponse({"ok": True})
    resp.delete_cookie(COOKIE, path="/")
    return resp


# ------------------------------------------------------------------ middleware

PROTECTED = ("/api/", "/files/", "/accounts/")
PUBLIC = ("/api/health", "/api/ping")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _origin_ok(request: Request, origin: str) -> bool:
    if origin == f"{request.url.scheme}://{request.url.netloc}":
        return True
    if origin in config.ALLOWED_ORIGINS:
        return True
    return bool(config.ALLOWED_ORIGIN_REGEX and re.fullmatch(config.ALLOWED_ORIGIN_REGEX, origin))


async def guard(request: Request, call_next) -> Response:
    """Exige login nas rotas de dados e barra POST/PUT/DELETE vindos de outros sites (CSRF)."""
    if request.method == "OPTIONS":
        return await call_next(request)
    origin = request.headers.get("origin")
    if request.method not in SAFE_METHODS and origin and not _origin_ok(request, origin):
        return JSONResponse({"detail": "Origem nao permitida"}, status_code=403)
    path = request.url.path
    if config.AUTH_ENABLED and path.startswith(PROTECTED) and not path.startswith(PUBLIC):
        if not current_user(request):
            return JSONResponse({"detail": "Entre na sua conta", "login": True}, status_code=401)
    return await call_next(request)


def require_admin(request: Request) -> dict[str, Any]:
    """Dependencia: so a conta admin (ou o PC sem login configurado) passa."""
    if not config.AUTH_ENABLED:
        return {"id": "local", "role": "admin"}
    u = current_user(request)
    if not u or u.get("role") != "admin":
        raise HTTPException(403, "Somente a conta administradora")
    return u


def features(request: Request) -> dict[str, Any]:
    if not config.AUTH_ENABLED:
        return ROLE_FEATURES["admin"]
    u = current_user(request)
    return (u or {}).get("features") or ROLE_FEATURES["user"]
