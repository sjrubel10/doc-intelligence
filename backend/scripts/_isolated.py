"""Run the real application against a throw-away database, so measurements never touch your data."""
import os
import sys
import tempfile
from pathlib import Path


def client():
    tmp = tempfile.mkdtemp(prefix="docintel-eval-")
    os.environ.update(DATABASE_URL=f"sqlite:///{tmp}/eval.db", DATA_DIR=tmp, INLINE_JOBS="true", ADMIN_PASSWORD="", APP_API_KEY="")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.db import init_db
    from app.main import app

    init_db()
    return TestClient(app), settings


def upload(api, path: Path) -> dict:
    with path.open("rb") as f:
        return api.post("/api/documents", files=[("files", (path.name, f.read()))]).json()["documents"][0]
