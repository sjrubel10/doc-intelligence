from app import validation
from app.db import SessionLocal
from app.models import Document, Invoice


def good():
    return {"invoice_number": "A1", "invoice_date": "2024-01-01", "supplier_name": "S", "customer_name": "C", "subtotal": 100.0, "tax": 10.0,
            "total": 110.0, "currency": "USD", "uncertain_fields": [],
            "line_items": [{"description": "x", "quantity": 2, "unit_price": 50, "amount": 100}]}


def codes(d):
    return {i["code"] for i in validation.validate(d)}


def test_clean_invoice_has_no_issues():
    assert validation.validate(good()) == []


def test_missing_fields():
    d = good(); d["invoice_number"] = None; d["total"] = None
    issues = validation.validate(d)
    assert sum(i["code"] == "missing_field" and i["severity"] == "error" for i in issues) == 2


def test_total_mismatch():
    d = good(); d["total"] = 120.0
    assert "total_mismatch" in codes(d)


def test_tolerance_allows_rounding():
    d = good(); d["total"] = 110.01
    assert "total_mismatch" not in codes(d)


def test_line_item_math_and_sum():
    d = good(); d["line_items"][0]["amount"] = 90
    c = codes(d)
    assert "line_item_mismatch" in c and "items_subtotal_mismatch" in c


def test_negative_future_invalid():
    d = good(); d["tax"] = -1; d["invoice_date"] = "2999-01-01"; d["currency"] = "XYZ"
    c = codes(d)
    assert {"negative_amount", "future_date", "invalid_currency"} <= c
    d["invoice_date"] = "2024-13-45"
    assert "invalid_date" in codes(d)


def test_uncertain_fields_flagged():
    d = good(); d["uncertain_fields"] = ["currency"]
    assert "uncertain_field" in codes(d)


def test_duplicate_detection():
    with SessionLocal() as db:
        db.add(Document(id="d1", filename="a", stored_path="x", size_bytes=1, sha256="h"))
        db.flush()
        db.add(Invoice(document_id="d1", data={}, source="rules", invoice_number="DUP-1", supplier_name="Acme", total=10.0))
        db.commit()
        assert validation.find_duplicates(db, "d2", {"invoice_number": "DUP-1", "supplier_name": "ACME", "total": 10.0})[0]["code"] == "duplicate_invoice"
        assert validation.find_duplicates(db, "d2", {"invoice_number": "DUP-1", "supplier_name": "Other Co"}) == []
        assert validation.find_duplicates(db, "d1", {"invoice_number": "DUP-1", "supplier_name": "Acme"}) == []
