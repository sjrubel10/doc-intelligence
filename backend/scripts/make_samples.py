"""Generate sample invoices (PDF, scanned images, Excel, CSV, broken files) for trying out the app.

    cd backend && .venv\\Scripts\\python scripts/make_samples.py [output_dir]

Default output: ../sample-invoices (with a README listing what each file should do).
PDFs are printed from HTML by Edge/Chrome so Bangla text is shaped correctly.
"""
from __future__ import annotations

import html
import random
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf
from PIL import Image, ImageFilter

OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[2] / "sample-invoices"
BROWSERS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
]
BROWSER = next((b for b in BROWSERS if Path(b).exists()), None)
random.seed(7)  # same files every run

CSS = """body{font-family:'Segoe UI','Nirmala UI',Arial,sans-serif;font-size:13px;margin:34px;color:#111}
h1{margin:0;font-size:26px;letter-spacing:2px}.top{display:flex;justify-content:space-between}
table{width:100%;border-collapse:collapse;margin-top:18px}th{background:#eee;text-align:left}
td,th{border:1px solid #bbb;padding:6px 8px}td.n,th.n{text-align:right}
.tot{width:46%;margin-left:54%}.tot td{border:0;border-bottom:1px solid #ddd}.b{font-weight:bold;font-size:15px}
.meta{margin-top:14px;line-height:1.7}"""


def invoice_html(*, title="INVOICE", labels=None, number="INV-1001", date="2024-03-15", supplier="ACME Supplies Ltd",
                 customer="Globex Corporation", currency="USD", items=None, subtotal=None, tax=None, total=None,
                 tax_label="Tax (10%)", style="us", show=("number", "date", "customer", "currency")):
    L = {"number": "Invoice No", "date": "Invoice Date", "from": "From", "to": "Bill To", "cur": "Currency",
         "desc": "Description", "qty": "Qty", "price": "Unit price", "amt": "Amount", "sub": "Subtotal", "total": "Total"}
    L.update(labels or {})
    items = items if items is not None else [("Widget A", 2, 50.0), ("Widget B", 1, 25.0), ("Service fee", 3, 10.0)]
    calc_sub = sum(i[1] * i[2] for i in items)
    subtotal = calc_sub if subtotal is None else subtotal
    tax = round(calc_sub * 0.10, 2) if tax is None else tax
    total = round(subtotal + tax, 2) if total is None else total
    m = lambda v: f"{v:,.2f}" if style == "us" else f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")  # noqa: E731
    def row(item):
        desc, qty, price, *override = item  # optional 4th value = a deliberately wrong printed amount
        amount = override[0] if override else qty * price
        return f"<tr><td>{html.escape(desc)}</td><td class=n>{qty}</td><td class=n>{m(price)}</td><td class=n>{m(amount)}</td></tr>"

    rows = "".join(row(i) for i in items)
    meta = [f"<b>{L['from']}:</b> {html.escape(supplier)}"]
    if "number" in show: meta.insert(0, f"<b>{L['number']}:</b> {number}")  # noqa: E701
    if "date" in show: meta.insert(1 if "number" in show else 0, f"<b>{L['date']}:</b> {date}")  # noqa: E701
    if "customer" in show: meta.append(f"<b>{L['to']}:</b> {html.escape(customer)}")  # noqa: E701
    if "currency" in show: meta.append(f"<b>{L['cur']}:</b> {currency}")  # noqa: E701
    return f"""<html><head><meta charset=utf-8><style>{CSS}</style></head><body>
<div class=top><div><h1>{html.escape(supplier.split()[0].upper())}</h1><div>{html.escape(supplier)}<br>12 Market Street</div></div><div><h1 style="font-size:22px">{title}</h1></div></div>
<div class=meta>{'<br>'.join(meta)}</div>
<table><tr><th>{L['desc']}</th><th class=n>{L['qty']}</th><th class=n>{L['price']}</th><th class=n>{L['amt']}</th></tr>{rows}</table>
<table class=tot><tr><td>{L['sub']}</td><td class=n>{m(subtotal)}</td></tr><tr><td>{tax_label}</td><td class=n>{m(tax)}</td></tr>
<tr class=b><td><b>{L['total']}</b></td><td class=n><b>{m(total)}{' ' + currency if style == 'eu' else ''}</b></td></tr></table></body></html>"""


def html_to_pdf(page_html: str, dest: Path):
    if not BROWSER:
        sys.exit("Edge or Chrome is needed to print the PDFs.")
    with tempfile.TemporaryDirectory() as td:
        src = Path(td) / "i.html"
        src.write_text(page_html, encoding="utf-8")
        subprocess.run([BROWSER, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={dest}", src.as_uri()],
                       check=False, capture_output=True, timeout=90)
    if not dest.exists():
        sys.exit(f"Could not create {dest}")


def first_page_png(pdf: Path, dpi=150) -> Image.Image:
    with pymupdf.open(pdf) as d:
        pix = d[0].get_pixmap(dpi=dpi)
        return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def scanify(img: Image.Image, angle=1.2, noise=10, blur=0.6) -> Image.Image:
    """Look like a flatbed scan: grey, slightly rotated, blurred, with speckle noise."""
    img = img.convert("L").rotate(angle, expand=True, fillcolor=240).filter(ImageFilter.GaussianBlur(blur))
    px = img.load()
    for _ in range(img.width * img.height // 60):
        x, y = random.randrange(img.width), random.randrange(img.height)
        px[x, y] = max(0, min(255, px[x, y] + random.randint(-noise * 6, noise * 3)))
    return img.convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    W = lambda name, **kw: html_to_pdf(invoice_html(**kw), OUT / name)  # noqa: E731

    W("01_clean_invoice.pdf")
    W("02_total_mismatch.pdf", number="INV-1002", total=199.0)
    W("03_line_item_math_error.pdf", number="INV-1003", items=[("Widget A", 2, 50.0, 90.0), ("Widget B", 1, 25.0), ("Service fee", 3, 10.0)], subtotal=145.0, tax=14.5, total=159.5)
    W("04_duplicate_of_01.pdf")  # same supplier + number as file 01 -> duplicate_invoice
    W("05_missing_fields.pdf", number="", show=("date", "currency"), supplier="Lakeside Stationers", items=[("Notebook", 5, 4.0)], subtotal=20.0, tax=2.0, total=22.0)
    W("06_ambiguous_date_and_dollar.pdf", number="INV-1006", date="03/04/2024", currency="$", show=("number", "date", "customer"), supplier="Blue Sky Traders", customer="Orion Ltd")
    W("07_european_format.pdf", number="RE-2024-0099", date="2024-04-03", supplier="Meyer GmbH", customer="Foo AG", currency="EUR", style="eu",
      items=[("Beratung", 10, 100.0), ("Reisekosten", 1, 250.0)], tax_label="MwSt 19%", tax=237.5, subtotal=1250.0, total=1487.5,
      labels={"number": "Rechnung Nr", "desc": "Beschreibung"})
    W("08_bangla_invoice.pdf", title="চালান", number="১০০১", date="১৫-০৩-২০২৩", supplier="রহমান ট্রেডার্স", customer="করিম এন্টারপ্রাইজ", currency="BDT",
      items=[("চাল (৫০ কেজি)", 2, 2500.0), ("ডাল (২০ কেজি)", 1, 2200.0)], tax_label="ভ্যাট", tax=1010.0, subtotal=7200.0, total=8210.0,
      labels={"number": "চালান নম্বর", "date": "তারিখ", "from": "সরবরাহকারী", "to": "ক্রেতা", "cur": "মুদ্রা", "desc": "বিবরণ", "qty": "পরিমাণ",
              "price": "একক দাম", "amt": "মোট", "sub": "উপমোট", "total": "সর্বমোট"})
    W("09_amount_due_layout.pdf", number="12345", title="INVOICE #12345", supplier="Northwind Traders", customer="Orion Ltd", labels={"total": "Amount Due", "number": "Invoice #"})

    # --- scanned / photographed versions (these need OCR) ---
    # 10-12 use their own invoice number so they are not duplicates of file 01
    html_to_pdf(invoice_html(number="SCAN-2001", supplier="Harbor Logistics", customer="Delta Foods"), OUT / "_tmp.pdf")
    clean2 = first_page_png(OUT / "_tmp.pdf")
    scanify(clean2).save(OUT / "10_scanned_invoice.png")
    html_to_pdf(invoice_html(number="SCAN-2002", supplier="Harbor Logistics", customer="Delta Foods"), OUT / "_tmp.pdf")
    small = scanify(first_page_png(OUT / "_tmp.pdf"), angle=-2.5, noise=14, blur=0.9)
    small = small.resize((small.width * 6 // 10, small.height * 6 // 10))
    small.save(OUT / "11_low_quality_photo.jpg", quality=35)
    # 12: a PDF that is only a picture of a page (no text layer)
    scan_png = OUT / "_scan.png"
    html_to_pdf(invoice_html(number="SCAN-2003", supplier="Harbor Logistics", customer="Delta Foods"), OUT / "_tmp.pdf")
    scanify(first_page_png(OUT / "_tmp.pdf"), angle=0.6).save(scan_png)
    with pymupdf.open() as d:
        pg = d.new_page(width=595, height=842)
        pg.insert_image(pg.rect, filename=str(scan_png))
        d.save(OUT / "12_scanned_pdf_no_text_layer.pdf")
    scan_png.unlink()
    (OUT / "_tmp.pdf").unlink()

    # --- spreadsheets ---
    import pandas as pd
    rows = [["Invoice No", "XL-3001"], ["Invoice Date", "2024-05-02"], ["From", "Sheet Co Ltd"], ["Bill To", "Buyer Inc"], ["Currency", "EUR"],
            ["Description", "Qty", "Unit price", "Amount"], ["Gadget", 4, 25, 100], ["Cable", 10, 3, 30], ["Subtotal", None, None, 130], ["Tax", None, None, 26], ["Total", None, None, 156]]
    pd.DataFrame(rows).to_excel(OUT / "13_invoice.xlsx", header=False, index=False)
    (OUT / "14_invoice.csv").write_text("Invoice No,CSV-4001\nInvoice Date,2024-06-10\nFrom,Csv Traders\nBill To,Alpha LLC\nCurrency,GBP\nPen,10,1.50,15.00\nPaper,2,6.00,12.00\nSubtotal,,,27.00\nTax (20%),,,5.40\nTotal,,,32.40\n", encoding="utf-8")

    # --- cross-verify pair: same invoice as PDF and Excel, but the Excel total differs ---
    W("15a_pair_pdf.pdf", number="PAIR-5001", supplier="Twin Corp", customer="Match Ltd", items=[("Part X", 3, 40.0)], subtotal=120.0, tax=12.0, total=132.0)
    pd.DataFrame([["Invoice No", "PAIR-5001"], ["Invoice Date", "2024-03-15"], ["From", "Twin Corp"], ["Bill To", "Match Ltd"], ["Currency", "USD"],
                  ["Part X", 3, 40, 120], ["Subtotal", None, None, 120], ["Tax", None, None, 12], ["Total", None, None, 135]]).to_excel(OUT / "15b_pair_excel_total_differs.xlsx", header=False, index=False)

    # --- files that must fail cleanly ---
    (OUT / "16_corrupted.pdf").write_bytes(b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nthis is not a real pdf\n")
    (OUT / "17_renamed_text_as_pdf.pdf").write_text("just some text pretending to be a PDF", encoding="utf-8")
    with pymupdf.open(OUT / "01_clean_invoice.pdf") as d:
        d.save(OUT / "18_password_protected.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    with pymupdf.open() as d:
        d.new_page()
        d.save(OUT / "19_blank_page.pdf")
    (OUT / "20_not_supported.txt").write_text("unsupported extension", encoding="utf-8")

    (OUT / "README.txt").write_text(README, encoding="utf-8")
    print(f"{len(list(OUT.iterdir()))} files in {OUT}")


README = """SAMPLE FILES - upload them all at once (drag the whole folder's files into the app).

File                                   Expected result
-------------------------------------  ---------------------------------------------------------------
01_clean_invoice.pdf                   Completed, no issues. Total 170.50 USD (3 line items).
02_total_mismatch.pdf                  Needs review: ERROR subtotal + tax != total (199.00 printed).
03_line_item_math_error.pdf            Needs review: ERROR line 1 (2 x 50 = 100, but 90 printed).
04_duplicate_of_01.pdf                 Needs review: ERROR duplicate_invoice (same supplier + INV-1001 as file 01).
05_missing_fields.pdf                  Needs review: ERROR invoice number missing; customer warning.
06_ambiguous_date_and_dollar.pdf       Date 03/04/2024 is NOT guessed (empty, "please verify"); "$" currency uncertain.
07_european_format.pdf                 Number RE-2024-0099, total 1487.50 EUR (read from "1.487,50"), German labels.
08_bangla_invoice.pdf                  Bangla labels and digits read: invoice 1001, total 8210 BDT.
09_amount_due_layout.pdf               Total 170.50 picked up from the "Amount Due" label.
10_scanned_invoice.png                 OCR used. Number SCAN-2001, total 170.50. OCR may miss a line, which is then flagged.
11_low_quality_photo.jpg               SCAN-2002. OCR on a small, noisy, tilted image; low-confidence warning is normal.
12_scanned_pdf_no_text_layer.pdf       SCAN-2003. PDF with only a picture: OCR used automatically. OCR can miss a row; then "line items sum != subtotal" is flagged (that is the safety net working).
13_invoice.xlsx                        Completed: XL-3001, total 156 EUR.
14_invoice.csv                         Completed: CSV-4001, total 32.40 GBP.
15a_pair_pdf.pdf + 15b_pair_...xlsx    Same invoice number on purpose, so 15b is flagged duplicate. Cross-verify tab: mismatch total 132 vs 135.
16_corrupted.pdf                       Failed with a clear message; "Reprocess" keeps failing (file is broken).
17_renamed_text_as_pdf.pdf             Failed: content does not match the extension.
18_password_protected.pdf              Failed: PDF is password-protected.
19_blank_page.pdf                      Needs review: nothing could be extracted, all fields missing.
20_not_supported.txt                   Rejected at upload: unsupported file type.

Other things to try: search "Globex" (keyword) and "invoice from a food supplier" (semantic), filters (status, supplier,
date, total), CSV/Excel export, "View original", editing a field or line item, Delete, Reprocess.
Regenerate with:  cd backend && .venv\\Scripts\\python scripts/make_samples.py
"""

if __name__ == "__main__":
    main()
