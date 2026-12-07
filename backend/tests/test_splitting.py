"""One file with many invoices: splitting, file-to-file cross-verification, progress and legacy .xls."""
import pandas as pd

from app import parsers, splitting
from app.config import settings
from tests.conftest import INVOICE, make_pdf
from tests.test_api import upload

COLUMNS = ["Invoice No", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"]


def invoice(number, total="137.50"):
    return INVOICE.replace("INV-1001", number).replace("Total: 137.50", f"Total: {total}")


def register(path, rows):
    pd.DataFrame(rows, columns=COLUMNS).to_excel(path, index=False)
    return path


def row(number, total=137.5):
    return [number, "2024-03-15", "ACME Supplies Ltd", "Globex Corporation", 125, 12.5, total, "USD"]


def docs_of(client, first_id):
    items = client.get("/api/documents", params={"limit": 2000}).json()["items"]
    return sorted((d for d in items if first_id in (d["id"], d["batch_id"])), key=lambda d: d["part"] or 1)


def test_pdf_with_several_invoices_is_split_by_number(client, tmp):
    pages = [invoice("SPL-1"), "SPL-1 continued\nthank you for your business", invoice("SPL-2"), invoice("SPL-3", "999.00")]
    first = upload(client, make_pdf(tmp / "bundle.pdf", "\f".join(pages)))["id"]
    docs = docs_of(client, first)
    assert [d["invoice_number"] for d in docs] == ["SPL-1", "SPL-2", "SPL-3"]
    assert [d["part_label"] for d in docs] == ["pages 1-2", "page 3", "page 4"]
    assert [d["status"] for d in docs] == ["completed", "completed", "needs_review"]  # only the wrong total is flagged


def test_reprocess_keeps_parts_and_delete_keeps_the_shared_file(client, tmp):
    first = upload(client, make_pdf(tmp / "two.pdf", invoice("KEEP-1") + "\f" + invoice("KEEP-2")))["id"]
    client.post(f"/api/documents/{first}/reprocess")
    one, two = docs_of(client, first)
    client.post(f"/api/documents/{two['id']}/reprocess")
    assert len(docs_of(client, first)) == 2
    client.delete(f"/api/documents/{one['id']}")
    assert client.get(f"/api/documents/{two['id']}/file").status_code == 200
    client.delete(f"/api/documents/{two['id']}")


def test_excel_register_gives_one_invoice_per_number(client, tmp):
    first = upload(client, register(tmp / "reg.xlsx", [row("REG-1"), row("REG-2", 500)]))["id"]
    a, b = docs_of(client, first)
    assert (a["invoice_number"], a["total"], a["status"]) == ("REG-1", 137.5, "completed")
    assert (b["invoice_number"], b["total"], b["status"]) == ("REG-2", 500.0, "needs_review")
    assert client.get(f"/api/documents/{a['id']}").json()["invoice"]["source"] == "table"


def test_csv_register_groups_line_items_and_flags_disagreeing_rows(tmp):
    (tmp / "lines.csv").write_text(
        "Invoice No,Description,Qty,Unit Price,Amount,Total\nL-1,Pen,2,5,10,15\n,Pad,1,5,5,\nL-2,Ink,1,9,9,9\nL-2,Cap,1,1,1,10\nGrand total,,,,,25\n"
    )
    segments = splitting.split(parsers.parse(tmp / "lines.csv", "lines.csv"))
    first, second = segments[0].data, segments[1].data
    assert len(segments) == 2 and first["total"] == 15.0 and [i["description"] for i in first["line_items"]] == ["Pen", "Pad"]
    assert "total" in second["uncertain_fields"]


def test_single_invoice_layouts_are_not_split(tmp):
    (tmp / "one.csv").write_text("Invoice No,CSV-9\nDescription,Qty,Unit Price,Amount\nPen,2,5,10\nTotal,,,10\n")
    assert len(splitting.split(parsers.parse(tmp / "one.csv", "one.csv"))) == 1


def test_pdf_against_excel_file(client, tmp):
    pdf = upload(client, make_pdf(tmp / "x.pdf", "\f".join([invoice("XV-1"), invoice("XV-2"), invoice("XV-3")])))["id"]
    xls = upload(client, register(tmp / "x.xlsx", [row("XV 1"), row("XV-2", 140), row("XV-4")]))["id"]
    r = client.post("/api/cross-verify/files", json={"left": pdf, "right": xls}).json()
    assert r["matched"] == 1 and not r["consistent"]
    assert r["different"][0]["invoice_number"] == "XV-2" and r["different"][0]["fields"] == [{"field": "total", "left": 137.5, "right": 140.0}]
    assert [x["invoice_number"] for x in r["only_left"]] == ["XV-3"] and [x["invoice_number"] for x in r["only_right"]] == ["XV-4"]
    listed = {f["id"]: f["invoices"] for f in client.get("/api/files").json()["items"]}
    assert listed[pdf] == 3 and listed[xls] == 3
    assert client.post("/api/cross-verify/files", json={"left": pdf, "right": pdf}).status_code == 422


def test_long_pdf_reports_progress(tmp):
    seen = []
    make_pdf(tmp / "long.pdf", "\f".join(["page with enough text to skip OCR"] * 25))
    parsed = parsers.parse(tmp / "long.pdf", "long.pdf", on_page=lambda done, total: seen.append((done, total)))
    assert seen[-1] == (25, 25) and len(parsed.page_texts) == 25


def test_legacy_xls(tmp):
    import xlwt  # test-only: writes the old binary Excel format

    book = xlwt.Workbook()
    sheet = book.add_sheet("S1")
    for r, values in enumerate([["Invoice No", "OLD-1"], ["Total", 42]]):
        for c, v in enumerate(values):
            sheet.write(r, c, v)
    book.save(str(tmp / "old.xls"))
    parsed = parsers.parse(tmp / "old.xls", "old.xls")
    assert parsed.kind == "xls" and "OLD-1" in parsed.text


def test_default_upload_limit_allows_large_scans():
    assert settings.max_upload_mb >= 200


def test_ocr_lookalike_in_invoice_number_is_flagged():
    from app.pipeline import _flag_ocr_lookalikes

    bad, good = {"invoice_number": "BlG-7", "uncertain_fields": []}, {"invoice_number": "Bill-7", "uncertain_fields": []}
    _flag_ocr_lookalikes(bad)
    _flag_ocr_lookalikes(good)
    assert bad["uncertain_fields"] == ["invoice_number"] and good["uncertain_fields"] == []
