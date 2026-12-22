"""Modo celular: o motor aceita conexoes da rede de casa (Wi-Fi), protegido por um codigo.

Ative abrindo scripts\\iniciar-celular.bat (CLIPFORGE_HOST=0.0.0.0). O PC continua livre
(127.0.0.1 nao precisa de codigo); qualquer outro aparelho precisa do codigo, que vai
embutido no QR code mostrado no Painel e fica salvo num cookie depois do 1o acesso.
"""
from __future__ import annotations

import secrets
import socket

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from . import config

COOKIE = "clipforge_key"
LOOPBACK = {"127.0.0.1", "::1", "localhost", "testclient"}
_KEY_FILE = config.DATA_DIR / "codigo_celular.txt"


def enabled() -> bool:
    return config.HOST not in ("127.0.0.1", "localhost", "::1")


def access_key() -> str:
    if _KEY_FILE.exists():
        k = _KEY_FILE.read_text(encoding="utf-8").strip()
        if k:
            return k
    k = "".join(secrets.choice("23456789ABCDEFGHJKMNPQRSTUVWXYZ") for _ in range(6))
    _KEY_FILE.write_text(k, encoding="utf-8")
    return k


def lan_ip() -> str:
    """IP do PC na rede local (nenhum pacote e enviado; so consulta a rota)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def is_local(request: Request) -> bool:
    if config.CLOUD:   # atras de proxy: o IP nao prova que e "o proprio PC"
        return False
    return (request.client.host if request.client else "") in LOOPBACK


def info() -> dict:
    ip, key = lan_ip(), access_key()
    url = f"http://{ip}:{config.PORT}/?key={key}"
    svg = None
    try:
        import qrcode
        import qrcode.image.svg

        svg = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, border=2).to_string(encoding="unicode")
    except Exception:  # noqa: BLE001  (sem a lib, a UI mostra so o link)
        pass
    return {"enabled": enabled(), "ip": ip, "port": config.PORT, "key": key,
            "url": url if enabled() else None, "qr_svg": svg if enabled() else None}


_LOGIN = """<!doctype html><html lang="pt-br"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ClipForge</title><body style="background:#05070d;color:#e2e8f0;font-family:system-ui;display:grid;place-items:center;min-height:100vh;margin:0">
<form method="get" action="/" style="padding:28px;border:1px solid #22d3ee55;border-radius:18px;background:#0b1220;max-width:320px;text-align:center">
<h2 style="margin:0 0 8px;letter-spacing:.15em;color:#67e8f9">CLIPFORGE</h2>
<p style="color:#94a3b8;font-size:14px">Digite o codigo que aparece no Painel do ClipForge no seu PC.{erro}</p>
<input name="key" autofocus autocapitalize="characters" style="font-size:24px;letter-spacing:.3em;text-align:center;width:100%;padding:10px;border-radius:10px;border:1px solid #334155;background:#020617;color:#fff">
<button style="margin-top:14px;width:100%;padding:12px;border:0;border-radius:10px;background:linear-gradient(90deg,#22d3ee,#d946ef);font-weight:700">Entrar</button>
</form></body></html>"""


async def guard(request: Request, call_next) -> Response:
    """Middleware: libera o proprio PC; outros aparelhos precisam do codigo."""
    if config.CLOUD or is_local(request):   # na nuvem quem protege e o login (obrigatorio)
        return await call_next(request)
    key = access_key()
    given = request.query_params.get("key", "").strip().upper()
    if given and secrets.compare_digest(given, key):
        resp = RedirectResponse(request.url.remove_query_params("key").path or "/", status_code=303)
        resp.set_cookie(COOKIE, key, max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax")
        return resp
    if secrets.compare_digest(request.cookies.get(COOKIE, ""), key):
        return await call_next(request)
    if request.url.path.startswith(("/api/", "/files/")):
        return JSONResponse({"detail": "Codigo de acesso necessario"}, status_code=401)
    erro = "<br><b style='color:#fda4af'>Codigo incorreto.</b>" if given else ""
    return HTMLResponse(_LOGIN.replace("{erro}", erro), status_code=401)
