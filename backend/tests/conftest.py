import os
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="docintel-test-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["DATA_DIR"] = _tmp
os.environ["INLINE_JOBS"] = "true"
os.environ["ANTHROPIC_API_KEY"] = ""
# Tests must not depend on the developer's .env: environment variables beat the .env file.
for _name in ("ADMIN_PASSWORD", "APP_API_KEY", "SECRET_KEY"):
    os.environ[_name] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402

init_db()
INVOICE = """ACME Supplies Ltd
Invoice No: INV-1001
Invoice Date: 2024-03-15
From: ACME Supplies Ltd
Bill To: Globex Corporation
Currency: USD
Widget A   2   50.00   100.00
Widget B   1   25.00   25.00
Subtotal: 125.00
Tax (10%): 12.50
Total: 137.50
"""


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def tmp(tmp_path) -> Path:
    return tmp_path


def make_pdf(path: Path, text: str = INVOICE):
    import pymupdf as fitz

    doc = fitz.open()
    for chunk in text.split("\f"):
        page = doc.new_page()
        page.insert_text((50, 60), chunk, fontsize=11)
    doc.save(path)
    return path


def make_image(path: Path, text: str = INVOICE, scale=1.0):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=int(30 * scale))
    lines = text.splitlines()
    img = Image.new("RGB", (1400, 60 + int(48 * scale) * len(lines)), "white")
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lines):
        d.text((40, 30 + i * int(48 * scale)), l, fill="black", font=font)
    img.save(path)
    return path
