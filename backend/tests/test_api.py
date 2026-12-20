"""Smoke test da API (sem transcricao real)."""
import os
import tempfile

os.environ.setdefault("CLIPFORGE_LOGIN", "off")
os.environ.setdefault("CLIPFORGE_DATA_DIR", tempfile.mkdtemp(prefix="clipforge_api_"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_health_and_presets():
    with TestClient(app) as c:
        h = c.get("/api/health").json()
        assert h["ffmpeg"] is True and h["encoder"]
        p = c.get("/api/presets").json()
        assert "viral" in p["presets"] and p["luts"] and "silence" in p["autoedit_defaults"]
        assert c.get("/api/media").status_code == 200
        assert c.get("/api/jobs/naoexiste").status_code == 404
        assert c.post("/api/clips/run", json={}).status_code == 400
        assert c.get("/files/../../etc/passwd").status_code == 404


def test_job_zip():
    import zipfile

    from app import config, db
    from app.main import _job_files

    with TestClient(app) as c:
        d = config.DATA_DIR / "media" / "zz"
        d.mkdir(parents=True, exist_ok=True)
        (d / "a.mp4").write_bytes(b"x" * 10)
        (d / "b.mp4").write_bytes(b"y" * 10)
        j = db.create_job("clips", {})
        db.update_job(j["id"], status="done", result={"media_id": "zz", "clips": [
            {"video": "/files/media/zz/a.mp4"}, {"video": "/files/media/zz/b.mp4"}, {"video": "/files/../../etc/passwd"}]})
        assert len(_job_files(db.get_job(j["id"]))) == 2
        r = c.get(f"/api/jobs/{j['id']}/zip")
        assert r.status_code == 200
        out = config.OUTPUT_DIR / "zips" / f"clipforge-clips-{j['id'][:8]}.zip"
        assert zipfile.ZipFile(out).namelist() == ["a.mp4", "b.mp4"]
        assert c.get("/api/jobs/naoexiste/zip").status_code == 404


def test_modo_celular():
    from app import lan

    with TestClient(app) as pc:
        i = pc.get("/api/lan").json()
        assert len(i["key"]) == 6 and i["ip"]
    with TestClient(app, client=("192.168.0.50", 5000), follow_redirects=False) as cel:
        assert cel.get("/api/media").status_code == 401
        assert cel.get("/api/lan").status_code in (401, 403)
        assert cel.get("/?key=ERRADO").status_code == 401
        r = cel.get(f"/?key={lan.access_key().lower()}")
        assert r.status_code == 303 and lan.COOKIE in r.headers["set-cookie"]
        assert cel.get("/api/media").status_code == 200
        assert cel.get("/api/lan").status_code == 403


def test_brands_assets_qc():
    import subprocess

    from app import config

    with TestClient(app) as c:
        assert c.get("/api/templates").status_code == 200
        png = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=64x32", "-frames:v", "1",
                              "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
        r = c.post("/api/assets/upload", files={"file": ("logo.png", png, "image/png")})
        assert r.status_code == 200 and r.json()["url"].startswith("/files/assets/")
        assert c.post("/api/assets/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 400
        b = c.post("/api/brands", json={"name": "Canal X", "highlight": "#FF0000", "logo": r.json()["url"], "lufs": -99}).json()
        assert b["lufs"] == -24 and b["logo"] == r.json()["url"]
        assert any(x["id"] == b["id"] for x in c.get("/api/brands").json())
        assert c.delete(f"/api/brands/{b['id']}").json()["ok"]
        # QC num video sintetico 1080x1920 com tela preta no comeco
        d = config.DATA_DIR / "outputs" / "qc"
        d.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=30:d=1",
                        "-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=2", "-f", "lavfi", "-i", "sine=f=300:d=3",
                        "-filter_complex", "[0][1]concat=n=2:v=1[v]", "-map", "[v]", "-map", "2:a",
                        "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(d / "v.mp4")], check=True)
        q = c.post("/api/qc", json={"video": "/files/outputs/qc/v.mp4"}).json()
        st = {x["id"]: x["status"] for x in q["checks"]}
        assert st["res"] == "ok" and st["fps"] == "ok" and st["black"] == "fail" and "lufs" in st
        assert c.post("/api/qc", json={"video": "/files/../../etc/passwd"}).status_code == 404


def test_cors_so_aceita_o_site_fixo_da_vercel():
    import re
    from app import config
    rx = config.ALLOWED_ORIGIN_REGEX
    assert re.fullmatch(rx, "https://clip-forge-rose.vercel.app")
    assert re.fullmatch(rx, "https://clip-forge-git-main-marcelo-0a91.vercel.app")
    assert not re.fullmatch(rx, "https://clip-forge-ladrao.vercel.app")
    assert not re.fullmatch(rx, "https://clip-forge-rose.vercel.app.evil.com")


def test_cookie_de_login_no_pc_vale_para_o_site_da_vercel():
    from starlette.requests import Request
    from starlette.responses import Response
    from app import auth

    def cookie(host):
        req = Request({"type": "http", "scheme": "http", "server": (host, 8000), "path": "/",
                       "headers": [(b"host", f"{host}:8000".encode())], "query_string": b""})
        resp = Response()
        auth._set_session_cookie(resp, req, "abc")
        return resp.headers["set-cookie"].lower()

    pc = cookie("127.0.0.1")
    assert "samesite=none" in pc and "secure" in pc
    rede = cookie("192.168.0.10")
    assert "samesite=lax" in rede and "secure" not in rede
