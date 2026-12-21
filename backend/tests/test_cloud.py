"""Motor na nuvem: login obrigatorio, so o dono entra, envio em partes e copia do banco."""
from __future__ import annotations

import hashlib
import os
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

TMP = Path(tempfile.mkdtemp(prefix="clipforge_cloud_"))
os.environ.setdefault("CLIPFORGE_LOGIN", "off")
os.environ.setdefault("CLIPFORGE_DATA_DIR", str(TMP / "data"))

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, cloud_runtime, config, db, main, security  # noqa: E402

from test_pipelines import make_video  # noqa: E402

OWNER = "dono@exemplo.com"
SITE = "https://clip-forge-rose.vercel.app"


@pytest.fixture
def cloud(monkeypatch, tmp_path):
    db.init_db()
    for k, v in dict(CLOUD=True, AUTH_ENABLED=True, PUBLIC_URL=SITE, SUPABASE_URL="https://sb.exemplo", SUPABASE_ANON_KEY="k",
                     ADMIN_EMAILS=set(), ADMIN_EMAILS_SHA256={hashlib.sha256(OWNER.encode()).hexdigest()},
                     ALLOWED_EMAILS={"amigo@exemplo.com"}, UPLOAD_TMP=tmp_path / "up", HOST="0.0.0.0").items():
        monkeypatch.setattr(config, k, v)
    monkeypatch.setattr(auth, "_password_limit", security.RateLimiter(8, 300))
    calls = []

    def fake_sb(method, path, *, json_body=None, token=None, params=None):
        calls.append((method, path, json_body, token))
        if path == "/token":
            if json_body["password"] != "certa123":
                raise auth.AuthError(auth._translate("Invalid login credentials"))
            return {"access_token": "at", "refresh_token": "rt", "expires_in": 3600,
                    "user": {"id": "u-" + json_body["email"], "email": json_body["email"], "email_confirmed_at": "2026"}}
        return {}

    monkeypatch.setattr(auth, "_sb", fake_sb)
    # a Vercel repassa por http interno: o motor nao ve https
    client = TestClient(main.app, base_url="http://motor.modal.run", client=("203.0.113.9", 1))
    client.calls = calls
    return client


def login(c, email=OWNER, password="certa123"):
    r = c.post("/auth/password", json={"email": email, "password": password}, headers={"Origin": SITE})
    if r.status_code == 200:   # o cookie e Secure e o cliente de teste fala http
        c.headers["Cookie"] = r.headers["set-cookie"].split(";")[0]
    return r


def test_nothing_open_without_login(cloud):
    assert cloud.get("/api/ping").json() == {"ok": True, "cloud": True}
    for path in ("/api/media", "/api/jobs", "/files/clipforge.db", "/api/lan"):
        assert cloud.get(path).status_code == 401, path
    assert cloud.post("/api/uploads", json={"name": "a.mp4", "size": 1}).status_code == 401


def test_password_login(cloud):
    assert "incorretos" in login(cloud, password="errada").json()["detail"]
    r = login(cloud)
    assert r.status_code == 200 and r.json()["user"]["role"] == "admin"
    cookie = r.headers["set-cookie"].lower()
    assert "secure" in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert cloud.get("/api/media").status_code == 200
    assert cloud.get("/api/media").headers["cache-control"] == "private, no-cache"
    assert cloud.put("/auth/password", json={"password": "curta"}).status_code == 422
    assert cloud.put("/auth/password", json={"password": "nova-senha-1"}).status_code == 200
    assert cloud.calls[-1] == ("PUT", "/user", {"password": "nova-senha-1"}, "at")


def test_only_owner_and_allowed_emails(cloud):
    r = login(cloud, "estranho@exemplo.com")
    assert r.status_code == 400 and "acesso" in r.json()["detail"]
    r = login(cloud, "amigo@exemplo.com")
    assert r.status_code == 200 and r.json()["user"]["role"] == "user"


def test_other_site_cannot_post(cloud):
    login(cloud)
    r = cloud.post("/api/uploads", json={"name": "a.mp4", "size": 1}, headers={"Origin": "https://mal.exemplo"})
    assert r.status_code == 403


def test_chunked_upload(cloud, tmp_path):
    login(cloud)
    src = tmp_path / "v.mp4"
    make_video(src, 320, 180, 3)
    data = src.read_bytes()
    info = {"name": "férias.mp4", "size": len(data)}
    up = cloud.post("/api/uploads", json=info).json()["id"]
    a, b = data[:5000], data[5000:]
    assert cloud.put(f"/api/uploads/{up}?offset=0", content=a).json() == {"received": 5000}
    assert cloud.put(f"/api/uploads/{up}?offset=0", content=a).json() == {"received": 5000}      # repetida
    assert cloud.put(f"/api/uploads/{up}?offset=9000", content=b).json() == {"received": 5000}   # fora de ordem
    assert cloud.post(f"/api/uploads/{up}/finish", json=info).status_code == 409
    assert cloud.put(f"/api/uploads/{up}?offset=5000", content=b).json() == {"received": len(data)}
    m = cloud.post(f"/api/uploads/{up}/finish", json=info).json()
    assert m["name"] == "férias.mp4" and m["width"] == 320
    assert not list(config.UPLOAD_TMP.iterdir())
    assert cloud.put("/api/uploads/..x?offset=0", content=b"x").status_code == 404
    assert cloud.post("/api/uploads", json={"name": "x.exe", "size": 5}).status_code == 400


def test_db_backup_roundtrip(monkeypatch, tmp_path):
    live, backup = tmp_path / "live.db", tmp_path / "vol.db"
    monkeypatch.setattr(config, "DB_PATH", live)
    monkeypatch.setattr(cloud_runtime, "BACKUP", backup)
    monkeypatch.setattr(cloud_runtime, "_saved_version", None)
    with sqlite3.connect(live) as c:
        c.execute("CREATE TABLE t (x)")
        c.execute("INSERT INTO t VALUES (7)")
    assert cloud_runtime.save_db() is True
    assert cloud_runtime.save_db() is False   # nada mudou
    live.unlink()
    cloud_runtime.restore_db()
    assert sqlite3.connect(live).execute("SELECT x FROM t").fetchone() == (7,)


def test_refuses_to_start_open(tmp_path):
    env = {**os.environ, "CLIPFORGE_CLOUD": "1", "CLIPFORGE_LOGIN": "off", "CLIPFORGE_DATA_DIR": str(tmp_path)}
    r = subprocess.run([sys.executable, "-c", "import app.config"], env=env, capture_output=True, text=True)
    assert r.returncode != 0 and "login e obrigatorio" in r.stderr
