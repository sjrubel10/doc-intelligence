import io

import pandas as pd

from tests.conftest import INVOICE, make_image, make_pdf


def upload(client, path, name=None):
    with open(path, "rb") as f:
        r = client.post("/api/documents", files=[("files", (name or path.name, f.read()))])
    assert r.status_code == 202, r.text
    return r.json()["documents"][0]


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_pdf_end_to_end(client, tmp):
    d = upload(client, make_pdf(tmp / "inv1.pdf", INVOICE.replace("INV-1001", "E2E-1")))
    r = client.get(f"/api/documents/{d['id']}").json()
    assert r["status"] == "completed", r
    assert r["invoice"]["data"]["invoice_number"] == "E2E-1" and r["invoice"]["data"]["total"] == 137.5
    assert [h["stage"] for h in r["history"]][0] == "parse"


def test_image_end_to_end(client, tmp):
    d = upload(client, make_image(tmp / "inv2.png", INVOICE.replace("INV-1001", "IMG-77")))
    r = client.get(f"/api/documents/{d['id']}").json()
    assert r["status"] in ("completed", "needs_review") and r["ocr_used"]
    assert "77" in (r["invoice"]["data"]["invoice_number"] or "")


def test_xlsx_and_csv(client, tmp):
    pd.DataFrame([["Invoice No", "XL-1"], ["Invoice Date", "2024-02-02"], ["From", "Sheet Co"], ["Bill To", "Buyer"], ["Currency", "EUR"], ["Subtotal", 100], ["Tax", 20], ["Total", 120]]).to_excel(tmp / "i.xlsx", header=False, index=False)
    r = client.get(f"/api/documents/{upload(client, tmp / 'i.xlsx')['id']}").json()
    assert r["status"] == "completed" and r["invoice"]["data"]["total"] == 120.0
    (tmp / "i.csv").write_text("Invoice No,CSV-1\nTotal,50.00\n")
    r = client.get(f"/api/documents/{upload(client, tmp / 'i.csv')['id']}").json()
    assert r["invoice"]["data"]["invoice_number"] == "CSV-1"


def test_corrupted_file_fails_and_can_be_reprocessed(client, tmp):
    (tmp / "broken.pdf").write_bytes(b"%PDF-1.4 nope")
    d = upload(client, tmp / "broken.pdf")
    r = client.get(f"/api/documents/{d['id']}").json()
    assert r["status"] == "failed" and r["error"]
    assert client.post(f"/api/documents/{d['id']}/reprocess").status_code == 202
    assert client.get(f"/api/documents/{d['id']}").json()["attempts"] == 2
    assert client.post("/api/documents/reprocess-failed").json()["requeued"] >= 1


def test_rejects_bad_extension_and_oversize(client, monkeypatch):
    r = client.post("/api/documents", files=[("files", ("x.exe", b"MZ"))]).json()
    assert "Unsupported" in r["documents"][0]["error"]
    from app.config import settings
    monkeypatch.setattr(settings, "max_upload_mb", 0)
    r = client.post("/api/documents", files=[("files", ("x.csv", b"a,b\n1,2\n"))]).json()
    assert "exceeds" in r["documents"][0]["error"]


def test_path_traversal_filename_is_sanitised(client):
    r = client.post("/api/documents", files=[("files", ("../../evil.csv", b"Invoice No,TRV-1\nTotal,1.00\n"))]).json()
    d = client.get(f"/api/documents/{r['documents'][0]['id']}").json()
    assert d["filename"] == "evil.csv"


def test_validation_flags_and_manual_correction(client, tmp):
    bad = INVOICE.replace("INV-1001", "BAD-1").replace("Total: 137.50", "Total: 999.00")
    d = upload(client, make_pdf(tmp / "bad.pdf", bad))
    r = client.get(f"/api/documents/{d['id']}").json()
    assert r["status"] == "needs_review" and any(i["code"] == "total_mismatch" for i in r["issues"])
    r = client.patch(f"/api/documents/{d['id']}/extraction", json={"fields": {"total": 137.5}}).json()
    assert r["status"] == "completed" and r["invoice"]["corrected"] and not any(i["code"] == "total_mismatch" for i in r["issues"])
    assert client.patch(f"/api/documents/{d['id']}/extraction", json={"fields": {"bogus": 1}}).status_code == 422


def test_duplicate_invoice_flagged(client, tmp):
    txt = INVOICE.replace("INV-1001", "DUPE-9")
    upload(client, make_pdf(tmp / "d1.pdf", txt))
    d2 = upload(client, make_pdf(tmp / "d2.pdf", txt))
    r = client.get(f"/api/documents/{d2['id']}").json()
    assert any(i["code"] == "duplicate_invoice" for i in r["issues"])


def test_filters_and_keyword_search(client, tmp):
    upload(client, make_pdf(tmp / "f.pdf", INVOICE.replace("INV-1001", "FIND-ME-42")))
    r = client.get("/api/documents", params={"q": "FIND-ME-42"}).json()
    assert r["total"] == 1
    assert client.get("/api/documents", params={"status": "failed"}).json()["total"] >= 1
    assert client.get("/api/documents", params={"min_total": 100000}).json()["total"] == 0
    r = client.get("/api/search", params={"q": "FIND-ME-42", "mode": "keyword"}).json()
    assert r["mode"] == "keyword" and len(r["items"]) == 1


def test_cross_verify(client, tmp):
    a = upload(client, make_pdf(tmp / "x1.pdf", INVOICE.replace("INV-1001", "XV-1")))["id"]
    b = upload(client, make_pdf(tmp / "x2.pdf", INVOICE.replace("INV-1001", "XV-1").replace("Total: 137.50", "Total: 150.00")))["id"]
    r = client.post("/api/cross-verify", json={"document_ids": [a, b]}).json()
    assert not r["consistent"] and any(m["field"] == "total" for m in r["mismatches"]) and "invoice_number" in r["matched_fields"]


def test_404_and_stats(client):
    assert client.get("/api/documents/nope").status_code == 404
    assert client.get("/api/stats").json()["total"] > 0


def test_api_key_enforced(client, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "app_api_key", "secret")
    assert client.get("/api/stats").status_code == 401
    assert client.get("/api/stats", headers={"X-API-Key": "secret"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_original_file_can_be_downloaded(client, tmp):
    src = make_pdf(tmp / "orig.pdf", INVOICE.replace("INV-1001", "FILE-1"))
    d = upload(client, src)
    r = client.get(f"/api/documents/{d['id']}/file")
    assert r.status_code == 200 and r.content == src.read_bytes()
    assert r.headers["content-disposition"].startswith("inline")
    assert client.get("/api/documents/nope/file").status_code == 404


def test_export_csv_and_xlsx_respect_filters(client, tmp):
    upload(client, make_pdf(tmp / "e1.pdf", INVOICE.replace("INV-1001", "EXP-1")))
    r = client.get("/api/export", params={"format": "csv", "q": "EXP-1"})
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    rows = r.content.decode("utf-8-sig").splitlines()
    assert rows[0].startswith("File,Part of file,Status,Invoice number") and len(rows) == 2 and "EXP-1" in rows[1]
    x = client.get("/api/export", params={"format": "xlsx", "q": "EXP-1"})
    ws = pd.read_excel(io.BytesIO(x.content))
    assert list(ws["Invoice number"]) == ["EXP-1"]
    assert client.get("/api/export", params={"format": "pdf"}).status_code == 422


def test_export_neutralises_formula_injection(client, tmp):
    (tmp / "evil.csv").write_text("Invoice No,EV-1\nFrom,=HYPERLINK(1)\nTotal,5.00\n")
    upload(client, tmp / "evil.csv")
    body = client.get("/api/export", params={"q": "evil.csv"}).content.decode("utf-8-sig")
    assert "'=HYPERLINK" in body and ",=HYPERLINK" not in body


def test_line_items_can_be_corrected(client, tmp):
    d = upload(client, make_pdf(tmp / "li.pdf", INVOICE.replace("INV-1001", "LI-1")))
    items = [{"description": "Gadget", "quantity": 3, "unit_price": 10, "amount": 30}]
    r = client.patch(f"/api/documents/{d['id']}/extraction", json={"fields": {"line_items": items}})
    assert r.status_code == 200
    assert r.json()["invoice"]["data"]["line_items"] == [{"description": "Gadget", "quantity": 3.0, "unit_price": 10.0, "amount": 30.0}]
    assert any(i["code"] == "items_subtotal_mismatch" for i in r.json()["issues"])


def test_migrations_create_schema_and_adopt_legacy_database(tmp_path, monkeypatch):
    """A fresh DB is built by Alembic; a DB made by the old create_all() is stamped, not re-created."""
    import sqlalchemy as sa

    from app import db
    from app.db import Base

    fresh = sa.create_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    monkeypatch.setattr(db, "engine", fresh)
    db.init_db()
    assert {"documents", "invoices", "validation_issues", "processing_events", "alembic_version"} <= set(sa.inspect(fresh).get_table_names())

    legacy = sa.create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    Base.metadata.create_all(legacy)
    monkeypatch.setattr(db, "engine", legacy)
    db.init_db()
    with legacy.connect() as c:
        assert c.execute(sa.text("select version_num from alembic_version")).scalar()


def test_delete_all_requires_confirmation_and_removes_everything(client, tmp):
    from pathlib import Path

    from app.db import SessionLocal
    from app.models import Document, ProcessingEvent, ValidationIssue

    d = upload(client, make_pdf(tmp / "da.pdf", INVOICE.replace("INV-1001", "DEL-ALL-1").replace("137.50", "999.00")))
    with SessionLocal() as db:
        path = Path(db.get(Document, d["id"]).stored_path)
    assert path.exists()

    assert client.delete("/api/documents").status_code == 400                       # no accidental call
    assert client.get("/api/stats").json()["total"] >= 1

    r = client.delete("/api/documents", params={"confirm": "true"})
    assert r.status_code == 200 and r.json()["deleted"] >= 1
    assert client.get("/api/stats").json()["total"] == 0
    assert not path.exists()                                                         # the uploaded file is gone too
    with SessionLocal() as db:                                                       # no orphans left behind
        assert db.query(Document).count() == db.query(ValidationIssue).count() == db.query(ProcessingEvent).count() == 0
    assert client.delete("/api/documents", params={"confirm": "true"}).json()["deleted"] == 0   # idempotent


def test_list_limit_is_capped(client):
    assert client.get("/api/documents", params={"limit": 2000}).status_code == 200
    assert client.get("/api/documents", params={"limit": 2001}).status_code == 422
