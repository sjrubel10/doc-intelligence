import pandas as pd
import pytest

from app import parsers
from tests.conftest import INVOICE, make_image, make_pdf


def test_digital_pdf_text_no_ocr(tmp):
    p = parsers.parse(make_pdf(tmp / "a.pdf"), "a.pdf")
    assert "INV-1001" in p.text and not p.ocr_used and p.kind == "pdf"


def test_multipage_pdf(tmp):
    text = "\f".join(f"Page content number {i} with enough text to count" for i in range(1, 6))
    p = parsers.parse(make_pdf(tmp / "m.pdf", text), "m.pdf")
    assert p.pages == 5 and "--- page 5 ---" in p.text


def test_scanned_pdf_uses_ocr(tmp):
    import pymupdf as fitz

    img = make_image(tmp / "i.png")
    doc = fitz.open()
    page = doc.new_page(width=800, height=900)
    page.insert_image(page.rect, filename=str(img))
    doc.save(tmp / "scan.pdf")
    p = parsers.parse(tmp / "scan.pdf", "scan.pdf")
    assert p.ocr_used and "INV-1001" in p.text.replace("l", "1").replace("O", "0") or "1001" in p.text


def test_image_ocr(tmp):
    p = parsers.parse(make_image(tmp / "x.png"), "x.png")
    assert p.ocr_used and "1001" in p.text and "137.50" in p.text


def test_poor_quality_small_image_still_read(tmp):
    from PIL import Image

    make_image(tmp / "big.png")
    im = Image.open(tmp / "big.png")
    im.resize((im.width // 2, im.height // 2)).save(tmp / "small.jpg", quality=35)
    p = parsers.parse(tmp / "small.jpg", "small.jpg")
    assert "1001" in p.text


def test_multipage_tiff(tmp):
    from PIL import Image

    make_image(tmp / "a.png", "Invoice No: AAA-111\nTotal: 10.00")
    make_image(tmp / "b.png", "Invoice No: BBB-222\nTotal: 20.00")
    a, b = Image.open(tmp / "a.png"), Image.open(tmp / "b.png")
    a.save(tmp / "m.tiff", save_all=True, append_images=[b])
    p = parsers.parse(tmp / "m.tiff", "m.tiff")
    assert p.pages == 2 and "AAA" in p.text and "BBB" in p.text


def test_xlsx_multiple_sheets(tmp):
    with pd.ExcelWriter(tmp / "s.xlsx") as w:
        pd.DataFrame([["Invoice No", "X-1"], ["Total", 99.5]]).to_excel(w, sheet_name="Main", header=False, index=False)
        pd.DataFrame([["Item", "Qty"], ["Pen", 3]]).to_excel(w, sheet_name="Items", header=False, index=False)
        pd.DataFrame().to_excel(w, sheet_name="Empty")
    p = parsers.parse(tmp / "s.xlsx", "s.xlsx")
    assert "=== Sheet: Main ===" in p.text and "Pen" in p.text and any("empty" in w for w in p.warnings)


def test_csv_semicolon_and_latin1(tmp):
    (tmp / "c.csv").write_bytes("Invoice;Total\nINV-9;12,5\nCafé;3\n".encode("cp1252"))
    p = parsers.parse(tmp / "c.csv", "c.csv")
    assert "INV-9" in p.text and "Café" in p.text


@pytest.mark.parametrize("name,content", [
    ("bad.pdf", b"%PDF-1.4 this is not really a pdf"),
    ("bad.png", b"\x89PNG\r\n\x1a\n garbage"),
    ("bad.xlsx", b"PK\x03\x04 garbage"),
    ("empty.csv", b""),
    ("fake.pdf", b"just text pretending"),
    ("evil.exe", b"MZ"),
])
def test_corrupted_files_raise_parse_error(tmp, name, content):
    (tmp / name).write_bytes(content)
    with pytest.raises(parsers.ParseError):
        parsers.parse(tmp / name, name)


def test_blank_image_fails_cleanly(tmp):
    from PIL import Image

    Image.new("RGB", (800, 800), "white").save(tmp / "blank.png")
    with pytest.raises(parsers.ParseError):
        parsers.parse(tmp / "blank.png", "blank.png")


def test_csv_with_ragged_rows_and_spaces_keeps_every_row(tmp):
    """Invoices are not rectangular: spaces in text must not be taken as delimiters and no row may be dropped."""
    f = tmp / "inv.csv"
    f.write_text("ACME Supplies Ltd\nInvoice No,INV-2001\nWidget A,2,50.00,100.00\nTotal,,,100.00\n", encoding="utf-8")
    text = parsers.parse(f, "inv.csv").text.splitlines()
    assert text == ["ACME Supplies Ltd", "Invoice No | INV-2001", "Widget A | 2 | 50.00 | 100.00", "Total | 100.00"]


def test_pdf_table_rows_stay_on_one_line(tmp):
    """Cells of a table row (label + value) must not be split onto separate lines."""
    import pymupdf as fitz

    path = tmp / "table.pdf"
    doc = fitz.open()
    page = doc.new_page()
    rows = [("Description", "Qty", "Unit price", "Amount"), ("Widget A", "2", "50.00", "100.00"), ("Total", "", "", "170.50")]
    for r, row in enumerate(rows):
        for x, cell in zip((50, 250, 340, 450), row):
            if cell:
                page.insert_text((x, 100 + r * 20), cell, fontsize=11)
    doc.save(path)
    lines = parsers.parse(path, "table.pdf").text.splitlines()
    assert "Widget A  2  50.00  100.00" in lines
    assert "Total  170.50" in lines


def test_bangla_pdf_glyph_pieces_and_repeated_signs_are_repaired(tmp, monkeypatch):
    """Some Bangla PDFs split a word into pieces and repeat a vowel sign; the label must still be readable."""
    class Page:
        def get_text(self, kind):
            h = 10
            # (x0, y0, x1, y1, text): 'ক্রে' + 'তাা:' separated by a 0.84h seam, then a real column 40h away
            return [(0, 0, 20, h, "ক্রে"), (28.4, 0, 50, h, "তাা:"), (450, 0, 480, h, "করিম")]

    text = parsers.page_text(Page())
    assert text == "ক্রেতা:  করিম"
