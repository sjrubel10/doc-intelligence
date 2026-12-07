"""Find the individual invoices inside one uploaded file.

* Paged documents (PDF, multi-page TIFF): a page that prints a *new* invoice number starts a new invoice;
  pages without a number continue the previous one.
* Spreadsheets / CSV "registers" (a header row, then one row per invoice or per line item): rows are grouped
  by invoice number and read directly from the cells - exact, no OCR or AI needed.

Anything else is one invoice. Two invoices printed on the same page are not separated.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import extraction
from .parsers import Parsed


@dataclass
class Segment:
    text: str
    label: str | None = None      # shown to the user, e.g. "pages 3-4"
    data: dict | None = None      # already structured (register rows); otherwise extracted from `text`


def split(parsed: Parsed) -> list[Segment]:
    segments = _split_register(parsed) if parsed.tables else _split_pages(parsed)
    return segments if segments else [Segment(parsed.text)]


# ---------------------------------------------------------------- paged documents
def _split_pages(parsed: Parsed) -> list[Segment]:
    groups: list[tuple[str | None, list[int]]] = []  # (invoice number, page indexes)
    for i, page in enumerate(parsed.page_texts):
        number = extraction.find_invoice_number(page)
        if not groups:
            groups.append((number, [i]))
        elif number and groups[-1][0] and number != groups[-1][0]:
            groups.append((number, [i]))
        else:
            known, pages = groups[-1]
            groups[-1] = (known or number, pages + [i])
    if len(groups) < 2:
        return []
    out = []
    for _, pages in groups:
        first, last = pages[0] + 1, pages[-1] + 1
        label = f"page {first}" if first == last else f"pages {first}-{last}"
        out.append(Segment("\n\n".join(f"--- page {p + 1} ---\n{parsed.page_texts[p]}" for p in pages), label))
    return out


# ---------------------------------------------------------------- spreadsheet registers
_ALIASES = {
    "invoice_number": r"(invoice|inv|bill|voucher|receipt)\s*(no|number|num|id)?|চালান\s*(নং|নম্বর)",
    "invoice_date": r"((invoice|bill)\s*)?date|তারিখ",
    "supplier_name": r"supplier|vendor|seller|supplier name|vendor name|সরবরাহকারী",
    "customer_name": r"customer|client|buyer|bill to|customer name|ক্রেতা",
    "currency": r"currency|curr",
    "subtotal": r"sub ?total|net( amount)?|taxable( amount| value)?",
    "tax": r"(tax|vat|gst)( amount)?|ভ্যাট",
    "total": r"(grand|invoice|gross)? ?total( amount)?|total (due|payable)|মোট",
    "description": r"description|item|product|particulars|item name",
    "quantity": r"qty|quantity",
    "unit_price": r"unit ?price|rate|price",
    "amount": r"amount|line ?total|line amount",
}
_HEADER_SCAN = 10


def _header_map(row: list[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for col, cell in enumerate(row):
        name = re.sub(r"[\s_.#:\-]+", " ", cell.lower()).strip()
        if cell.strip().endswith("#") and name in ("invoice", "inv", "bill"):
            name += " no"
        for field, pattern in _ALIASES.items():
            if field not in found and re.fullmatch(pattern, name):
                found[field] = col
                break
    return found


def _split_register(parsed: Parsed) -> list[Segment]:
    """Only a real register qualifies: invoice-number + money columns and at least two different numbers."""
    groups: dict[str, list[tuple[str, int, list[str], dict[str, int]]]] = {}
    for sheet, rows in parsed.tables:
        for h, row in enumerate(rows[:_HEADER_SCAN]):
            cols = _header_map(row)
            if "invoice_number" in cols and ({"total", "amount"} & cols.keys()) and len(cols) >= 3:
                break
        else:
            continue
        number = None
        for r, cells in enumerate(rows[h + 1:], start=h + 2):
            cell = lambda c: cells[c].strip() if c < len(cells) else ""  # noqa: E731
            given = cell(cols["invoice_number"])
            summary = r"total|মোট"
            if re.search(summary, given, re.I) or (not given and any(re.search(summary, c, re.I) for c in cells)):
                continue  # a summary row under the register
            number = given or number  # blank number = further line of the same invoice
            if number and any(c.strip() for c in cells):
                groups.setdefault(number, []).append((sheet, r, cells, cols))
    if len(groups) < 2:
        return []
    return [_from_rows(number, rows) for number, rows in groups.items()]


def _from_rows(number: str, rows) -> Segment:
    data: dict = {k: None for k in extraction.FIELDS}
    data["invoice_number"], data["line_items"] = number, []
    uncertain: list[str] = []
    seen: dict[str, set] = {}
    lines = []
    for sheet, r, cells, cols in rows:
        get = lambda f: (cells[cols[f]].strip() or None) if f in cols and cols[f] < len(cells) else None  # noqa: E731
        for f in ("invoice_date", "supplier_name", "customer_name", "currency", "subtotal", "tax", "total"):
            if get(f) is not None:
                seen.setdefault(f, set()).add(get(f))
                data[f] = data[f] if data[f] is not None else get(f)
        if any(get(f) for f in ("description", "quantity", "unit_price")):
            data["line_items"].append({f: get(f) for f in ("description", "quantity", "unit_price", "amount")})
        lines.append(" | ".join(c for c in cells if c.strip()))
    uncertain += [f for f, values in seen.items() if len(values) > 1]  # rows disagree -> ask a human
    if data["invoice_date"]:
        iso = extraction.parse_date(str(data["invoice_date"]).split(" ")[0] if re.match(r"\d{4}-", str(data["invoice_date"])) else str(data["invoice_date"]))[0]
        if iso is None:
            uncertain.append("invoice_date")
        data["invoice_date"] = iso
    # A register with only an "amount" column and one row per invoice states the invoice total there.
    if data["total"] is None and not data["line_items"] and len(rows) == 1:
        _, _, cells, cols = rows[0]
        if "amount" in cols and cols["amount"] < len(cells):
            data["total"] = cells[cols["amount"]] or None
    data["uncertain_fields"] = uncertain
    first_sheet = rows[0][0]
    where = f"row {rows[0][1]}" if len(rows) == 1 else f"rows {rows[0][1]}-{rows[-1][1]}"
    label = f"{first_sheet}, {where}" if first_sheet else where
    return Segment("\n".join(lines), label[:100], extraction.normalize(data))
