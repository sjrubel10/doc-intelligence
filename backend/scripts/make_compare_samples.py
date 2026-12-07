"""Two files for trying "Compare files": a PDF holding several invoices and an Excel register of the same ones."""
from pathlib import Path

import pandas as pd
import pymupdf as fitz

OUT = Path(__file__).resolve().parents[2] / "sample-invoices"
COLUMNS = ["Invoice No", "Invoice Date", "Supplier", "Customer", "Subtotal", "Tax", "Total", "Currency"]


def row(n: int, subtotal: float) -> list:
    return [f"CMP-{n:03d}", f"2024-04-{n:02d}", "Delta Print Works", "Rupali Stores", subtotal, round(subtotal * 0.1, 2), round(subtotal * 1.1, 2), "USD"]


def main():
    rows = [row(n, 100.0 * n) for n in range(1, 7)]
    doc = fitz.open()
    for number, day, supplier, customer, sub, tax, total, currency in rows[:5]:  # CMP-006 is only in the register
        text = (f"{supplier}\nInvoice No: {number}\nInvoice Date: {day}\nFrom: {supplier}\nBill To: {customer}\nCurrency: {currency}\n"
                f"Printing service   1   {sub:.2f}   {sub:.2f}\nSubtotal: {sub:.2f}\nTax (10%): {tax:.2f}\nTotal: {total:.2f}\n")
        doc.new_page().insert_text((50, 60), text, fontsize=11)
    doc.save(OUT / "21_five_invoices_in_one.pdf")
    register = [list(r) for r in rows if r[0] != "CMP-004"]  # CMP-004 is only in the PDF
    register[1][6] = 250.0                                    # CMP-002: wrong total in the register
    pd.DataFrame(register, columns=COLUMNS).to_excel(OUT / "22_invoice_register.xlsx", index=False)


if __name__ == "__main__":
    main()
