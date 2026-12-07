"""Generate the labelled evaluation set into evaluation/dataset (files + labels.json). Deterministic (fixed seed).

The layouts, label wordings and date styles are deliberately varied, and were not all taken from what the
rule-based extractor supports. The set is synthetic: see docs/EVALUATION.md for what that means.
"""
from __future__ import annotations

import io
import json
import random
import shutil
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pymupdf as fitz
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path(__file__).resolve().parents[2] / "evaluation" / "dataset"
rng = random.Random(20261207)

SUPPLIERS = ["Northwind Traders", "Meghna Paper House", "Blue River Textiles", "Sunrise Electronics Ltd", "Padma Food Supplies", "Kestrel Office Goods", "Orion Hardware Co", "Delta Print Works"]
CUSTOMERS = ["Globex Corporation", "Rupali Stores", "Initech Bangladesh", "Umbrella Retail", "Shapla Enterprise", "Wayne Logistics"]
ITEMS = ["A4 paper ream", "Toner cartridge", "Office chair", "LED panel", "Cotton roll", "Basmati rice bag", "Steel bracket", "Printed flyer", "USB cable", "Desk lamp"]
NUMBER_LABELS = ["Invoice No:", "Invoice #", "Invoice Number:", "Bill No.", "Ref:", "Document No:"]
DATE_LABELS = ["Invoice Date:", "Date:", "Dated:", "Issue Date:"]
DATE_FORMATS = ["%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%d %b %Y", "%d-%b-%Y"]
SUPPLIER_LABELS = ["From:", "Supplier:", "Vendor:", None]      # None = letterhead only
CUSTOMER_LABELS = ["Bill To:", "Customer:", "Sold To:", "Client:", "Buyer:"]
SUBTOTAL_LABELS = ["Subtotal", "Sub Total", "Net Amount"]
TAX_LABELS = ["VAT (15%)", "Tax", "GST", "VAT"]
TOTAL_LABELS = ["Total", "Grand Total", "Total Due", "Amount Payable", "Invoice Total"]
CURRENCIES = ["USD", "EUR", "GBP", "BDT"]


def invoice(i: int) -> dict:
    items = []
    for name in rng.sample(ITEMS, rng.randint(1, 5)):
        q, u = rng.randint(1, 12), rng.choice([4.5, 12, 25, 99.9, 150, 480, 1250])
        items.append({"description": name, "quantity": q, "unit_price": u, "amount": round(q * u, 2)})
    sub = round(sum(x["amount"] for x in items), 2)
    tax = round(sub * rng.choice([0.05, 0.1, 0.15]), 2)
    return {
        "invoice_number": f"{rng.choice(['INV', 'BL', 'NW', 'SR'])}-{2024000 + i}",
        "invoice_date": str(date(2024, 1, 1) + timedelta(days=rng.randint(0, 600))),
        "supplier_name": rng.choice(SUPPLIERS), "customer_name": rng.choice(CUSTOMERS),
        "subtotal": sub, "tax": tax, "total": round(sub + tax, 2), "currency": rng.choice(CURRENCIES), "line_items": items,
    }


def lines(v: dict) -> list[tuple[str, ...]]:
    """One visual row per tuple (cells are placed in columns)."""
    day = date.fromisoformat(v["invoice_date"]).strftime(rng.choice(DATE_FORMATS))
    money = lambda x: f"{x:,.2f}"  # noqa: E731
    supplier_label = rng.choice(SUPPLIER_LABELS)
    out = [(v["supplier_name"],)] if supplier_label is None else [("INVOICE",), (f"{supplier_label} {v['supplier_name']}",)]
    out += [
        (f"{rng.choice(NUMBER_LABELS)} {v['invoice_number']}",), (f"{rng.choice(DATE_LABELS)} {day}",),
        (f"{rng.choice(CUSTOMER_LABELS)} {v['customer_name']}",), (f"Currency: {v['currency']}",),
        ("Description", "Qty", "Unit price", "Amount"),
    ]
    out += [(x["description"], str(x["quantity"]), money(x["unit_price"]), money(x["amount"])) for x in v["line_items"]]
    out += [("", "", rng.choice(SUBTOTAL_LABELS), money(v["subtotal"])), ("", "", rng.choice(TAX_LABELS), money(v["tax"])), ("", "", rng.choice(TOTAL_LABELS), money(v["total"]))]
    return out


def pdf(path: Path, rows):
    doc = fitz.open()
    page, y = doc.new_page(), 60
    for cells in rows:
        for x, text in zip((50, 300, 370, 470) if len(cells) > 1 else (50,), cells):
            if text:
                page.insert_text((x, y), text, fontsize=11)
        y += 22
    doc.save(path)


def image(path: Path, rows, quality: str):
    font = ImageFont.load_default(size=28)
    img = Image.new("L", (1300, 90 + 50 * len(rows)), 255)
    d = ImageDraw.Draw(img)
    for n, cells in enumerate(rows):
        for x, text in zip((60, 620, 780, 1040) if len(cells) > 1 else (60,), cells):
            d.text((x, 40 + 50 * n), text, fill=0, font=font)
    if quality == "noisy":  # skewed, blurred, grainy "phone photo"
        img = img.rotate(rng.uniform(-2.5, 2.5), expand=True, fillcolor=235).filter(ImageFilter.GaussianBlur(0.9))
        noise = Image.effect_noise(img.size, 28)
        img = Image.blend(img, noise, 0.12)
    elif quality == "small":  # low resolution
        img = img.resize((img.width // 2, img.height // 2), Image.BILINEAR)
    img.convert("RGB").save(path, quality=60) if path.suffix == ".jpg" else img.save(path)


def sheet(path: Path, rows):
    width = max(len(r) for r in rows)
    frame = pd.DataFrame([list(r) + [""] * (width - len(r)) for r in rows])
    if path.suffix == ".csv":
        frame.to_csv(path, header=False, index=False)
    else:
        frame.to_excel(path, header=False, index=False)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    labels, n = [], 0

    def add(kind, ext, writer):
        nonlocal n
        n += 1
        value = invoice(n)
        name = f"{n:03d}_{kind}.{ext}"
        writer(OUT / name, lines(value))
        labels.append({"file": name, "category": kind, "expected": value})

    for _ in range(30):
        add("digital_pdf", "pdf", pdf)
    for quality, ext in (("clean", "png"), ("noisy", "jpg"), ("small", "png")):
        for _ in range(6):
            add(f"scan_{quality}", ext, lambda p, r, q=quality: image(p, r, q))
    for _ in range(8):
        add("excel", "xlsx", sheet)
    for _ in range(8):
        add("csv", "csv", sheet)
    good = (OUT / labels[0]["file"]).read_bytes()
    for name, content in (("truncated.pdf", good[:120]), ("renamed.png", b"this is not an image"), ("empty.csv", b""), ("garbage.xlsx", b"PK\x03\x04garbage")):
        (OUT / f"broken_{name}").write_bytes(content)
        labels.append({"file": f"broken_{name}", "category": "broken", "expected": None})
    (OUT / "labels.json").write_text(json.dumps(labels, indent=1), encoding="utf-8")
    print(f"{len(labels)} files written to {OUT}")


if __name__ == "__main__":
    main()
