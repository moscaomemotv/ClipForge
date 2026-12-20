"""Vinculo das contas das redes (YouTube, Instagram/Facebook via Meta, TikTok) por OAuth.

- Os client secrets ficam so no .env do PC. O navegador nunca ve token nenhum.
- Os tokens de cada conta ficam cifrados (security.encrypt) na tabela social_accounts, separados
  por dono (usuario logado; "local" quando o login esta desligado).
- Redirecionamento cadastrado nos apps: {CLIPFORGE_PUBLIC_URL ou http://127.0.0.1:8000}/accounts/callback/<rede>
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.responses import Response

from . import auth, config, db, security

log = logging.getLogger("clipforge.accounts")
router = APIRouter(tags=["accounts"])
STATE_COOKIE = "cf_oauth"


class AccountError(RuntimeError):
    pass


# ------------------------------------------------------------------ definicao das redes

GOOGLE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
                 "https://www.googleapis.com/auth/youtube.readonly"]
META_SCOPES = ["instagram_basic", "instagram_content_publish", "pages_show_list",
               "pages_read_engagement", "business_management"]
TIKTOK_SCOPES = ["user.info.basic", "video.publish", "video.upload"]

PLATFORMS: dict[str, dict[str, Any]] = {
    "youtube": {"label": "YouTube", "provider": "google", "publish": True,
                "help": "Google Cloud Console > YouTube Data API v3 > credencial OAuth (Aplicativo da Web)."},
    "instagram": {"label": "Instagram", "provider": "meta", "publish": True,
                  "help": "Conta Profissional (Criador ou Empresa) ligada a uma Página do Facebook + app na Meta for Developers."},
    "tiktok": {"label": "TikTok", "provider": "tiktok", "publish": True,
               "help": "App no TikTok for Developers com Login Kit e Content Posting API."},
    "facebook": {"label": "Facebook", "provider": "meta", "publish": False,
                 "help": "Usa a mesma conexão da Meta (vincule pelo Instagram). Publicação direta de Reels no Facebook vem na próxima fase."},
    "kwai": {"label": "Kwai", "provider": None, "publish": False,
             "help": "O Kwai não tem API pública de publicação: o ClipForge gera o vídeo e o texto prontos para você postar."},
}


def provider_configured(provider: str | None) -> bool:
    return {
        "google": bool(config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET),
        "meta": bool(config.META_APP_ID and config.META_APP_SECRET),
        "tiktok": bool(config.TIKTOK_CLIENT_KEY and config.TIKTOK_CLIENT_SECRET),
    }.get(provider or "", False)


def _redirect_uri(request: Request, provider: str) -> str:
    return f"{auth.base_url(request)}/accounts/callback/{provider}"


def _graph(path: str) -> str:
    return f"https://graph.facebook.com/{config.META_GRAPH_VERSION}/{path.lstrip('/')}"


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400 or (isinstance(data, dict) and data.get("error") and not data.get("access_token")):
        err = data.get("error") if isinstance(data, dict) else None
        msg = (err.get("message") if isinstance(err, dict) else None) or data.get("error_description") \
            or data.get("message") or (err if isinstance(err, str) else None) or f"HTTP {r.status_code}"
        raise AccountError(str(msg))
    return data


# ------------------------------------------------------------------ persistencia

def _save_account(owner: str, platform: str, account_id: str, name: str, avatar: str | None,
                  tokens: dict[str, Any], extra: dict[str, Any] | None = None) -> None:
    now = time.time()
    row = db.fetchone("SELECT id FROM social_accounts WHERE owner=? AND platform=? AND account_id=?",
                      (owner, platform, account_id))
    enc = security.encrypt(tokens)
    if row:
        db.execute("UPDATE social_accounts SET name=?, avatar=?, extra=?, tokens=?, updated_at=? WHERE id=?",
                   (name, avatar, json.dumps(extra or {}), enc, now, row["id"]))
    else:
        db.execute("INSERT INTO social_accounts (id, owner, platform, account_id, name, avatar, extra, tokens,"
                   " created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (uuid.uuid4().hex[:12], owner, platform, account_id, name, avatar,
                    json.dumps(extra or {}), enc, now, now))


def list_accounts(owner: str) -> list[dict[str, Any]]:
    rows = db.fetchall("SELECT id, platform, account_id, name, avatar, extra, created_at FROM social_accounts"
                       " WHERE owner=? ORDER BY created_at", (owner,))
    for r in rows:
        r["extra"] = json.loads(r["extra"] or "{}")
    return rows


def get_account(owner: str, account_id: str) -> dict[str, Any]:
    row = db.fetchone("SELECT * FROM social_accounts WHERE owner=? AND id=?", (owner, account_id))
    if not row:
        raise AccountError("Conta nao encontrada. Vincule de novo.")
    row["extra"] = json.loads(row["extra"] or "{}")
    row["tokens"] = security.decrypt(row["tokens"])
    return row


def _update_tokens(row_id: str, tokens: dict[str, Any]) -> None:
    db.execute("UPDATE social_accounts SET tokens=?, updated_at=? WHERE id=?",
               (security.encrypt(tokens), time.time(), row_id))


def fresh_token(acc: dict[str, Any]) -> str:
    """Access token valido da conta (renova com o refresh token quando faltar < 2 min)."""
    tok = acc["tokens"]
    if tok.get("expires_at", 0) - 120 > time.time() or not tok.get("refresh_token"):
        return tok["access_token"]
    if acc["platform"] == "youtube":
        data = _json(httpx.post("https://oauth2.googleapis.com/token", data={
            "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}, timeout=20))
    elif acc["platform"] == "tiktok":
        data = _json(httpx.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
            "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}, timeout=20))
    else:
        return tok["access_token"]
    tok = {**tok, "access_token": data["access_token"],
           "refresh_token": data.get("refresh_token") or tok["refresh_token"],
           "expires_at": time.time() + float(data.get("expires_in") or 3600)}
    _update_tokens(acc["id"], tok)
    acc["tokens"] = tok
    return tok["access_token"]


# ------------------------------------------------------------------ OAuth: inicio e retorno

def _auth_url(provider: str, redirect: str, state: str, challenge: str) -> str:
    if provider == "google":
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
            "client_id": config.GOOGLE_CLIENT_ID, "redirect_uri": redirect, "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES), "access_type": "offline", "prompt": "consent",
            "include_granted_scopes": "true", "state": state,
            "code_challenge": challenge, "code_challenge_method": "S256"})
    if provider == "meta":
        return f"https://www.facebook.com/{config.META_GRAPH_VERSION}/dialog/oauth?" + urlencode({
            "client_id": config.META_APP_ID, "redirect_uri": redirect, "state": state,
            "scope": ",".join(META_SCOPES), "response_type": "code"})
    if provider == "tiktok":
        return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode({
            "client_key": config.TIKTOK_CLIENT_KEY, "redirect_uri": redirect, "state": state,
            "scope": ",".join(TIKTOK_SCOPES), "response_type": "code"})
    raise AccountError("Rede sem login")


def _finish_google(owner: str, code: str, redirect: str, verifier: str) -> list[str]:
    data = _json(httpx.post("https://oauth2.googleapis.com/token", data={
        "code": code, "client_id": config.GOOGLE_CLIENT_ID, "client_secret": config.GOOGLE_CLIENT_SECRET,
        "redirect_uri": redirect, "grant_type": "authorization_code", "code_verifier": verifier}, timeout=20))
    tok = {"access_token": data["access_token"], "refresh_token": data.get("refresh_token"),
           "expires_at": time.time() + float(data.get("expires_in") or 3600), "scope": data.get("scope")}
    ch = _json(httpx.get("https://www.googleapis.com/youtube/v3/channels",
                         params={"part": "snippet,statistics", "mine": "true"},
                         headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=20))
    items = ch.get("items") or []
    if not items:
        raise AccountError("Essa conta Google nao tem canal no YouTube. Crie o canal e tente de novo.")
    names = []
    for it in items:
        sn = it.get("snippet") or {}
        stats = it.get("statistics") or {}
        _save_account(owner, "youtube", it["id"], sn.get("title", "Canal"),
                      ((sn.get("thumbnails") or {}).get("default") or {}).get("url"), tok,
                      {"subscribers": stats.get("subscriberCount"), "custom_url": sn.get("customUrl")})
        names.append(sn.get("title", "Canal"))
    return names


def _finish_meta(owner: str, code: str, redirect: str) -> list[str]:
    short = _json(httpx.get(_graph("oauth/access_token"), params={
        "client_id": config.META_APP_ID, "client_secret": config.META_APP_SECRET,
        "redirect_uri": redirect, "code": code}, timeout=20))
    long = _json(httpx.get(_graph("oauth/access_token"), params={
        "grant_type": "fb_exchange_token", "client_id": config.META_APP_ID,
        "client_secret": config.META_APP_SECRET, "fb_exchange_token": short["access_token"]}, timeout=20))
    user_token = long["access_token"]
    expires = time.time() + float(long.get("expires_in") or 60 * 86400)
    pages = _json(httpx.get(_graph("me/accounts"), params={
        "fields": "id,name,access_token,picture{url},instagram_business_account{id,username,profile_picture_url}",
        "access_token": user_token, "limit": "50"}, timeout=20)).get("data") or []
    names = []
    for pg in pages:
        ig = pg.get("instagram_business_account")
        page_tok = {"access_token": pg.get("access_token") or user_token, "user_token": user_token,
                    "expires_at": expires}
        _save_account(owner, "facebook", pg["id"], pg.get("name", "Pagina"),
                      ((pg.get("picture") or {}).get("data") or {}).get("url"), page_tok, {})
        if ig:
            _save_account(owner, "instagram", ig["id"], "@" + (ig.get("username") or "instagram"),
                          ig.get("profile_picture_url"), page_tok, {"page_id": pg["id"], "page_name": pg.get("name")})
            names.append("@" + (ig.get("username") or "instagram"))
    if not names:
        raise AccountError("Nenhuma conta profissional do Instagram ligada as suas Paginas do Facebook. "
                           "No app do Instagram: Configuracoes > Tipo de conta > Profissional, e ligue a uma Pagina.")
    return names


def _finish_tiktok(owner: str, code: str, redirect: str) -> list[str]:
    data = _json(httpx.post("https://open.tiktokapis.com/v2/oauth/token/", data={
        "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
        "code": code, "grant_type": "authorization_code", "redirect_uri": redirect},
        headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=20))
    tok = {"access_token": data["access_token"], "refresh_token": data.get("refresh_token"),
           "expires_at": time.time() + float(data.get("expires_in") or 86400), "scope": data.get("scope")}
    info = _json(httpx.get("https://open.tiktokapis.com/v2/user/info/",
                           params={"fields": "open_id,display_name,avatar_url"},
                           headers={"Authorization": f"Bearer {tok['access_token']}"}, timeout=20))
    u = (info.get("data") or {}).get("user") or {}
    _save_account(owner, "tiktok", u.get("open_id") or data.get("open_id", "tiktok"),
                  u.get("display_name") or "TikTok", u.get("avatar_url"), tok, {})
    return [u.get("display_name") or "TikTok"]


# ------------------------------------------------------------------ rotas

@router.get("/api/accounts")
def accounts_list(request: Request) -> dict[str, Any]:
    owner = auth.owner(request)
    accs = list_accounts(owner)
    base = auth.base_url(request)
    platforms = []
    for key, p in PLATFORMS.items():
        platforms.append({"id": key, "label": p["label"], "publish": p["publish"], "help": p["help"],
                          "provider": p["provider"], "configured": provider_configured(p["provider"]),
                          "redirect_uri": f"{base}/accounts/callback/{p['provider']}" if p["provider"] else None,
                          "accounts": [a for a in accs if a["platform"] == key]})
    return {"platforms": platforms}


@router.delete("/api/accounts/{acc_id}")
def accounts_delete(acc_id: str, request: Request) -> dict[str, bool]:
    owner = auth.owner(request)
    row = db.fetchone("SELECT * FROM social_accounts WHERE owner=? AND id=?", (owner, acc_id))
    if not row:
        raise HTTPException(404, "Conta nao encontrada")
    tok = security.decrypt(row["tokens"])
    try:  # revoga no provedor quando da (best effort)
        if row["platform"] == "youtube" and tok.get("refresh_token"):
            httpx.post("https://oauth2.googleapis.com/revoke", data={"token": tok["refresh_token"]}, timeout=10)
        elif row["platform"] == "tiktok":
            httpx.post("https://open.tiktokapis.com/v2/oauth/revoke/", data={
                "client_key": config.TIKTOK_CLIENT_KEY, "client_secret": config.TIKTOK_CLIENT_SECRET,
                "token": tok.get("access_token", "")}, timeout=10)
    except httpx.HTTPError:
        pass
    db.execute("DELETE FROM social_accounts WHERE id=?", (acc_id,))
    return {"ok": True}


@router.get("/accounts/connect/{platform}")
def connect(platform: str, request: Request) -> Response:
    p = PLATFORMS.get(platform)
    if not p or not p["provider"]:
        raise HTTPException(404, "Essa rede nao tem login")
    provider = p["provider"]
    if not provider_configured(provider):
        raise HTTPException(400, f"Configure as chaves de {p['label']} no arquivo .env (veja o README).")
    state = security.new_token(24)
    verifier, challenge = security.pkce_pair()
    redirect = _redirect_uri(request, provider)
    resp = RedirectResponse(_auth_url(provider, redirect, state, challenge), status_code=302)
    resp.set_cookie(STATE_COOKIE, security.encrypt({"s": state, "v": verifier, "p": provider,
                                                    "o": auth.owner(request)}),
                    max_age=900, httponly=True, samesite="lax", secure=request.url.scheme == "https",
                    path="/accounts")
    return resp


@router.get("/accounts/callback/{provider}")
def oauth_callback(provider: str, request: Request, code: str | None = None, state: str | None = None,
                   error: str | None = None, error_description: str | None = None) -> Response:
    def done(msg: str, ok: bool) -> Response:
        page = "#channel" if provider == "google" else "#social"
        r = RedirectResponse("/?" + urlencode({"conta_ok" if ok else "conta_erro": msg[:240]}) + page,
                             status_code=303)
        r.delete_cookie(STATE_COOKIE, path="/accounts")
        return r

    ck = security.decrypt(request.cookies.get(STATE_COOKIE))
    if error or error_description:
        return done(error_description or error or "Autorizacao cancelada", False)
    if not code or not state or ck.get("s") != state or ck.get("p") != provider:
        return done("A autorizacao expirou ou veio de outra aba. Tente de novo.", False)
    if ck.get("o") != auth.owner(request):
        return done("Voce trocou de conta no meio da autorizacao. Tente de novo.", False)
    redirect = _redirect_uri(request, provider)
    try:
        if provider == "google":
            names = _finish_google(ck["o"], code, redirect, ck["v"])
        elif provider == "meta":
            names = _finish_meta(ck["o"], code, redirect)
        elif provider == "tiktok":
            names = _finish_tiktok(ck["o"], code, redirect)
        else:
            return done("Provedor desconhecido", False)
    except (AccountError, httpx.HTTPError, KeyError) as e:
        log.warning("OAuth %s falhou: %s", provider, e)
        return done(f"Nao consegui vincular: {e}", False)
    return done("Conta vinculada: " + ", ".join(names), True)
