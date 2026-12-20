"""Area YouTube (edicao por estilo + SFX + trilha + thumbnails), Redes Sociais, login e cofre."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_yt_"))
os.environ.setdefault("CLIPFORGE_LOGIN", "off")
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from fastapi.testclient import TestClient  # noqa: E402

from app import config, db, security  # noqa: E402
from app.core import ffmpeg, media, sfx  # noqa: E402
from app.modules import captions  # noqa: E402
from app.modules.social import pipeline as social  # noqa: E402
from app.modules.youtube import pipeline as yt  # noqa: E402
from app.modules.youtube import styles, thumbnail  # noqa: E402

from test_pipelines import Ctx, fake_transcript, make_video  # noqa: E402


@pytest.fixture(scope="module")
def video():
    from app.core.luts import ensure_luts

    db.init_db()
    ensure_luts()
    sfx.ensure_sfx()
    src = TMP / "yt.mp4"
    make_video(src, 1280, 720, 30)
    meta = media.register_file(src, "teste youtube.mp4")
    captions.transcript_path(meta["id"]).write_text(json.dumps(fake_transcript(30)), encoding="utf-8")
    return meta


def test_sfx_library():
    sfx.ensure_sfx()
    names = sfx.list_sfx()
    for n in ("whoosh", "pop", "boom", "riser", "ding"):
        assert n in names
        assert ffmpeg.probe(sfx.path(n))["duration"] > 0.02


def test_detect_style():
    words = [{"w": w, "s": i, "e": i + 0.5} for i, w in enumerate(
        "hoje no gameplay de minecraft a partida ficou insana nessa ranked o boss".split())]
    assert styles.detect_style(words, 60)[0] == "gaming"
    assert styles.detect_style([], 60)[0] == "vlog"


def test_youtube_edit_full(video, monkeypatch):
    music_dir = TMP / "music"
    (music_dir / "energia").mkdir(parents=True)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i",
                    "sine=f=330:d=8", str(music_dir / "energia" / "trilha.wav")], check=True)
    monkeypatch.setattr(config, "MUSIC_DIR", music_dir)
    job = db.create_job("youtube_edit", {})
    res = yt.job_youtube_edit(Ctx(job["id"]), {
        "media_id": video["id"], "style": "gaming", "title": "Testei por 7 dias",
        "sfx": {"density": 1.0}, "thumbnail": {"enabled": True}})
    out = config.DATA_DIR / res["video"].removeprefix("/files/").split("?")[0]
    info = ffmpeg.probe(out)
    assert info["has_audio"] and info["has_video"] and info["duration"] > 5
    assert res["style"] == "gaming" and res["report"]["music"] == "trilha.wav"
    assert len(res["sfx_events"]) >= 1
    assert len(res["thumbnails"]) == 3
    for t in res["thumbnails"]:
        p = config.DATA_DIR / t["url"].removeprefix("/files/").split("?")[0]
        from PIL import Image

        assert Image.open(p).size == (1280, 720) and p.stat().st_size < 2_000_000
    assert res["post"]["titles"][0] == "Testei por 7 dias"
    assert "#" in res["post"]["description"]


def test_thumbnail_texts_and_fit():
    words = [{"w": w, "s": 0, "e": 1} for w in "dinheiro dinheiro investir investir investir agora".split()]
    texts = thumbnail.suggest_texts("", words)
    assert len(texts) == 3 and any("INVESTIR" in t for t in texts)
    lines, font = thumbnail.fit_text("O SEGREDO DO DINHEIRO", "Anton", 600, 500, 3)
    assert 1 <= len(lines) <= 3 and font.size > 40


def test_chapters():
    words = [{"w": "palavra", "s": float(i), "e": i + 0.5} for i in range(0, 600, 2)]
    caps = yt.chapters(words, 600)
    assert caps[0]["t"] == 0 and len(caps) >= 3


def test_social_pack(video):
    job = db.create_job("social_pack", {})
    res = social.job_social_pack(Ctx(job["id"]), {"media_id": video["id"], "n_clips": 1, "min_dur": 8,
                                                  "max_dur": 20, "networks": ["tiktok", "youtube"]})
    c = res["clips"][0]
    assert set(c["posts"]) == {"tiktok", "youtube"}
    assert c["posts"]["youtube"]["title"].endswith("#Shorts") and len(c["posts"]["youtube"]["title"]) <= 100
    assert "#fyp" in c["posts"]["tiktok"]["caption"]


def test_vault_roundtrip():
    enc = security.encrypt({"access_token": "segredo"})
    assert "segredo" not in enc
    assert security.decrypt(enc)["access_token"] == "segredo"
    assert security.decrypt("lixo") == {}
    v, c = security.pkce_pair()
    assert len(v) >= 43 and "=" not in c


def test_auth_guard_and_csrf(monkeypatch):
    from app.main import app

    with TestClient(app) as cl:
        assert cl.get("/auth/config").json()["enabled"] is False
        assert cl.get("/api/accounts").status_code == 200
        r = cl.post("/api/brands", json={}, headers={"Origin": "https://site-malicioso.vercel.app"})
        assert r.status_code == 403
        monkeypatch.setattr(config, "AUTH_ENABLED", True)
        assert cl.get("/api/media").status_code == 401
        assert cl.get("/files/qualquer.mp4").status_code == 401
        assert cl.get("/api/health").status_code == 200
        # sessao valida (simulada) libera
        raw = security.new_token()
        import time

        db.execute("INSERT INTO sessions (id_hash, user_id, profile, tokens, created_at, expires_at) VALUES (?,?,?,?,?,?)",
                   (security.hash_token(raw), "u1", json.dumps({"id": "u1", "name": "Teste"}),
                    security.encrypt({"access_token": "x", "expires_at": time.time() + 3600}),
                    time.time(), time.time() + 3600))
        cl.cookies.set("cf_session", raw)
        assert cl.get("/api/media").status_code == 200
        assert cl.get("/auth/me").json()["user"]["id"] == "u1"
        assert cl.get("/auth/login/github").status_code == 404
        loc = cl.get("/auth/login/tiktok", follow_redirects=False).headers["location"]
        assert "provider=custom%3Atiktok" in loc and "code_challenge=" in loc
        assert "provider=facebook" in cl.get("/auth/login/facebook", follow_redirects=False).headers["location"]


def test_accounts_need_keys():
    from app.main import app

    with TestClient(app) as cl:
        plats = {p["id"]: p for p in cl.get("/api/accounts").json()["platforms"]}
        assert {"youtube", "instagram", "tiktok", "kwai"} <= set(plats)
        if not config.GOOGLE_CLIENT_ID:
            assert plats["youtube"]["configured"] is False
            assert cl.get("/accounts/connect/youtube", follow_redirects=False).status_code == 400
        assert cl.post("/api/publish", json={"account_id": "nao", "video": "/files/x.mp4"}).status_code == 404


def test_admin_role(monkeypatch):
    from app import auth
    from app.main import app

    monkeypatch.setattr(config, "ADMIN_EMAILS", {"dono@exemplo.com"})
    base = {"id": "a1", "email": "Dono@exemplo.com"}
    assert auth.role_for(base) == "user"                                   # nao verificado
    assert auth.role_for({**base, "email_confirmed_at": "2026-12-20"}) == "admin"
    assert auth.role_for({**base, "identities": [{"identity_data": {"email": "dono@exemplo.com",
                                                                     "email_verified": True}}]}) == "admin"
    assert auth.role_for({"id": "b", "email": "outro@exemplo.com", "email_confirmed_at": "x"}) == "user"

    import time

    def session(uid: str, prof: dict) -> str:
        raw = security.new_token()
        db.execute("INSERT INTO sessions (id_hash, user_id, profile, tokens, created_at, expires_at) VALUES (?,?,?,?,?,?)",
                   (security.hash_token(raw), uid, json.dumps(prof), security.encrypt({"access_token": "x",
                    "expires_at": time.time() + 3600}), time.time(), time.time() + 3600))
        return raw

    with TestClient(app) as cl:
        monkeypatch.setattr(config, "AUTH_ENABLED", True)
        cl.cookies.set("cf_session", session("u2", auth._profile({"id": "u2", "email": "outro@exemplo.com",
                                                                  "email_confirmed_at": "x"})))
        assert cl.get("/auth/me").json()["user"]["role"] == "user"
        assert cl.get("/api/admin/overview").status_code == 403
        cl.cookies.set("cf_session", session("a1", auth._profile({**base, "email_confirmed_at": "x"})))
        r = cl.get("/api/admin/overview")
        assert r.status_code == 200 and any(u["role"] == "admin" for u in r.json()["users"])


def test_oauth_app_keys_saved_encrypted_and_popup_connect(monkeypatch):
    """Chaves do app cadastradas pela tela: secret cifrado, nunca devolvido, e o botao abre a autorizacao."""
    from app import accounts
    from app.main import app

    db.init_db()
    for k in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"):
        monkeypatch.setattr(config, k, "")
    c = TestClient(app)
    h = {"Origin": "http://testserver"}
    assert not next(a for a in c.get("/api/accounts/apps").json()["apps"] if a["id"] == "google")["configured"]
    assert c.get("/accounts/connect/youtube", follow_redirects=False).status_code == 400
    bad = c.put("/api/accounts/apps/google", json={"client_id": "abc123", "client_secret": "segredo-xyz"}, headers=h)
    assert bad.status_code == 400
    cid = "1234567890-abcdefghijklmnop.apps.googleusercontent.com"
    r = c.put("/api/accounts/apps/google", json={"client_id": cid, "client_secret": "GOCSPX-segredo"}, headers=h)
    assert r.status_code == 200 and r.json()["configured"]
    row = db.fetchone("SELECT * FROM oauth_apps WHERE provider='google'")
    assert "GOCSPX" not in row["secret"]
    assert accounts.app_creds("google") == (cid, "GOCSPX-segredo")
    listed = c.get("/api/accounts/apps").text
    assert "GOCSPX" not in listed and cid not in listed
    go = c.get("/accounts/connect/youtube?popup=1", follow_redirects=False)
    assert go.status_code == 302 and go.headers["location"].startswith("https://accounts.google.com/")
    assert "1234567890-abcdefghijklmnop" in go.headers["location"]
    # volta cancelada na janelinha: pagina que avisa a aba e fecha
    state = go.headers["location"].split("state=")[1].split("&")[0]
    back = c.get(f"/accounts/callback/google?error=access_denied&state={state}")
    assert back.status_code == 200 and "clipforge-contas" in back.text
    assert c.delete("/api/accounts/apps/google", headers=h).status_code == 200
    assert accounts.app_creds("google") == ("", "")


def test_email_login_by_link_uses_pkce(monkeypatch):
    """E-mail sem {{ .Token }} no template: o link do Supabase volta em /auth/callback e vira sessao."""
    import httpx as _httpx

    from app import auth
    from app.main import app

    db.init_db()
    monkeypatch.setattr(config, "AUTH_ENABLED", True)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://exemplo.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "sb_publishable_teste")
    calls = []

    def fake_request(method, url, headers=None, json=None, params=None, timeout=None):
        calls.append((method, url, json, params))
        if url.endswith("/otp"):
            return _httpx.Response(200, json={})
        if url.endswith("/token"):
            assert json["auth_code"] == "abc" and json["code_verifier"]
            return _httpx.Response(200, json={
                "access_token": "at", "refresh_token": "rt", "expires_in": 3600,
                "user": {"id": "u1", "email": "a@b.com", "email_confirmed_at": "2026-01-01",
                         "app_metadata": {"provider": "email"}, "user_metadata": {}}})
        return _httpx.Response(404, json={})

    monkeypatch.setattr(auth.httpx, "request", fake_request)
    c = TestClient(app)
    r = c.post("/auth/otp", json={"email": "A@b.com"}, headers={"Origin": "http://testserver"})
    assert r.status_code == 200 and r.json()["link"] is True
    _, url, body, params = calls[0]
    assert body["email"] == "a@b.com" and body["code_challenge_method"] == "s256" and body["code_challenge"]
    assert params["redirect_to"].endswith("/auth/callback")
    back = c.get("/auth/callback?code=abc", follow_redirects=False)
    assert back.status_code == 303 and "auth_error" not in back.headers["location"]
    assert auth.COOKIE in back.cookies or auth.COOKIE in c.cookies
    assert c.get("/auth/config").json()["user"]["email"] == "a@b.com"
