"""CSV / Excel export of extracted invoices (one summary row per document)."""
from __future__ import annotations

import csv
import io

from openpyxl import Workbook

COLUMNS = [
    ("filename", "File"), ("part_label", "Part of file"), ("status", "Status"), ("invoice_number", "Invoice number"), ("invoice_date", "Invoice date"),
    ("supplier_name", "Supplier"), ("customer_name", "Customer"), ("subtotal", "Subtotal"), ("tax", "Tax"),
    ("total", "Total"), ("currency", "Currency"), ("line_items", "Line items"), ("issues", "Issues"),
]


def _row(doc) -> list:
    data = doc.invoice.data if doc.invoice else {}
    values = {
        "filename": doc.filename, "part_label": doc.part_label, "status": doc.status, "line_items": len(data.get("line_items") or []) if data else "",
        "issues": "; ".join(f"{i.severity}: {i.message}" for i in doc.issues),
    }
    return [values[k] if k in values else data.get(k) for k, _ in COLUMNS]


def _safe(v):
    """Neutralise spreadsheet formula injection (a cell starting with = + - @ would be executed by Excel)."""
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v


def build(docs, fmt: str) -> tuple[bytes, str, str]:
    header = [h for _, h in COLUMNS]
    rows = [[_safe(c) for c in _row(d)] for d in docs]
    if fmt == "xlsx":
        wb = Workbook()
        ws = wb.active
        ws.title = "Invoices"
        ws.append(header)
        for r in rows:
            ws.append(["" if c is None else c for c in r])
        ws.freeze_panes = "A2"
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(48, max(12, max(len(str(c.value or "")) for c in col) + 2))
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "xlsx"
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(header)
    w.writerows(["" if c is None else c for c in r] for r in rows)
    return ("﻿" + buf.getvalue()).encode("utf-8"), "text/csv; charset=utf-8", "csv"  # BOM so Excel reads UTF-8
