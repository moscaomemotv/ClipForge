"""Smoke test da API (sem transcricao real)."""
import os
import tempfile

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
