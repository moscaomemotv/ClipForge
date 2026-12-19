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
