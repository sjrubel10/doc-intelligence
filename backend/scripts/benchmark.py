"""Large-document benchmark: a 1000-page digital PDF and a scanned (image-only) PDF, end to end.

    python scripts/benchmark.py [--pages 1000] [--scanned 30]
"""
from __future__ import annotations

import argparse
import io
import tempfile
import time
from pathlib import Path

import pymupdf as fitz
from _isolated import client, upload

ROOT = Path(__file__).resolve().parents[2]


def page_lines(i: int) -> str:
    return (f"Kestrel Office Goods\nInvoice No: BIG-{i:05d}\nInvoice Date: 2024-03-15\nFrom: Kestrel Office Goods\nBill To: Globex Corporation\nCurrency: USD\n"
            "Widget A   2   50.00   100.00\nWidget B   1   25.00   25.00\nSubtotal: 125.00\nTax (10%): 12.50\nTotal: 137.50\n")


def digital(path: Path, pages: int):
    doc = fitz.open()
    for i in range(pages):
        doc.new_page().insert_text((50, 60), page_lines(i), fontsize=11)
    doc.save(path, deflate=True)


def scanned(path: Path, pages: int):
    source, out = fitz.open(), fitz.open()
    for i in range(pages):
        source.new_page().insert_text((50, 60), page_lines(i), fontsize=12)
        png = source[i].get_pixmap(dpi=150).tobytes("png")
        out.new_page().insert_image(fitz.Rect(0, 0, 595, 842), stream=png)
    out.save(path, deflate=True)


def run(api, path: Path, pages: int) -> dict:
    started = time.perf_counter()
    doc = upload(api, path)
    seconds = time.perf_counter() - started
    first = api.get(f"/api/documents/{doc['id']}").json()
    docs = api.get("/api/documents", params={"limit": 2000, "q": ""}).json()["items"]
    mine = [d for d in docs if doc["id"] in (d["id"], d["batch_id"])]
    totals = sum(d["total"] == 137.5 for d in mine)
    numbers = sum((d["invoice_number"] or "").startswith("BIG-") for d in mine)
    flagged = sum(d["status"] == "needs_review" for d in mine)
    return {"pages": pages, "mb": path.stat().st_size / 1e6, "seconds": seconds, "invoices": len(mine), "totals": totals, "numbers": numbers, "flagged": flagged, "status": first["status"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pages", type=int, default=1000)
    parser.add_argument("--scanned", type=int, default=30)
    args = parser.parse_args()
    api, _ = client()
    tmp = Path(tempfile.mkdtemp())
    out = ["## Large-document benchmark", "", "Upload to finished (parse, split, extract, validate, store, semantic index), one invoice per page, one worker.", "",
           "| Document | Pages | Size | Total time | Per page | Invoices found | Total correct | Number exact | Flagged for review |", "|---|---|---|---|---|---|---|---|---|"]
    with api:
        for name, make, pages in (("Digital PDF", digital, args.pages), ("Scanned PDF (OCR)", scanned, args.scanned)):
            path = tmp / f"{name.split()[0].lower()}.pdf"
            make(path, pages)
            r = run(api, path, pages)
            out.append(f"| {name} | {r['pages']} | {r['mb']:.1f} MB | {r['seconds']:.1f} s | {r['seconds'] / r['pages']:.2f} s | {r['invoices']} | {r['totals']} | {r['numbers']} | {r['flagged']} |")
            print(out[-1], r["status"], flush=True)
    per = r["seconds"] / r["pages"]
    out += ["", f"A 1000-page **scanned** PDF was not run in full: at {per:.2f} s per page it would take about **{per * 1000 / 60:.0f} minutes** (extrapolation). Progress is shown page by page.", ""]
    (ROOT / "evaluation" / "benchmark.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    main()
