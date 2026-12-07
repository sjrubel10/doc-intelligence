"""Rule-based validation of extracted invoices. Pure functions + a DB duplicate check."""
from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Invoice

REQUIRED = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "total", "currency"]
ISO_CURRENCIES = {"USD", "EUR", "GBP", "BDT", "INR", "AUD", "CAD", "JPY", "CNY", "AED", "SGD", "CHF", "SAR", "MYR", "NZD", "HKD", "SEK", "NOK", "DKK", "ZAR", "PKR", "LKR", "THB", "IDR", "KRW", "BRL", "MXN", "TRY", "RUB", "PLN"}


def _d(x) -> Decimal | None:
    return None if x is None else Decimal(str(x))


def issue(code, severity, field, message):
    return {"code": code, "severity": severity, "field": field, "message": message}


def validate(data: dict, uncertain: list[str] | None = None, tol: float | None = None) -> list[dict]:
    tol = Decimal(str(settings.amount_tolerance if tol is None else tol))
    issues: list[dict] = []

    for f in REQUIRED:
        if data.get(f) in (None, ""):
            issues.append(issue("missing_field", "error" if f in ("invoice_number", "total") else "warning", f, f"'{f}' is missing"))
    for f in uncertain or data.get("uncertain_fields") or []:
        issues.append(issue("uncertain_field", "warning", f, f"'{f}' was extracted with low certainty - please verify"))

    sub, tax, tot = _d(data.get("subtotal")), _d(data.get("tax")), _d(data.get("total"))
    for name, v in (("subtotal", sub), ("tax", tax), ("total", tot)):
        if v is not None and v < 0:
            issues.append(issue("negative_amount", "error", name, f"'{name}' is negative ({v})"))
    if tot is not None and tot == 0:
        issues.append(issue("zero_total", "warning", "total", "Total is zero"))

    if sub is not None and tax is not None and tot is not None:
        if abs(sub + tax - tot) > tol:
            issues.append(issue("total_mismatch", "error", "total", f"subtotal ({sub}) + tax ({tax}) = {sub + tax}, but total is {tot}"))
    elif sub is not None and tot is not None and tax is None and abs(sub - tot) > tol:
        issues.append(issue("total_mismatch", "warning", "total", f"subtotal ({sub}) differs from total ({tot}) and no tax was found"))
    if sub is not None and tax is not None and sub > 0 and tax > sub:
        issues.append(issue("tax_exceeds_subtotal", "warning", "tax", "Tax is larger than the subtotal"))

    items = data.get("line_items") or []
    amounts = []
    for i, it in enumerate(items, 1):
        q, u, a = _d(it.get("quantity")), _d(it.get("unit_price")), _d(it.get("amount"))
        if q is not None and u is not None and a is not None and abs(q * u - a) > tol:
            issues.append(issue("line_item_mismatch", "error", f"line_items[{i}]", f"Line {i}: {q} x {u} = {q * u}, but amount is {a}"))
        if a is not None:
            amounts.append(a)
            if a < 0:
                issues.append(issue("negative_amount", "warning", f"line_items[{i}]", f"Line {i} amount is negative"))
    if amounts:
        s = sum(amounts)
        if sub is not None and abs(s - sub) > tol:
            issues.append(issue("items_subtotal_mismatch", "error", "subtotal", f"Line items sum to {s}, but subtotal is {sub}"))
        elif sub is None and tot is not None and tax is None and abs(s - tot) > tol:
            issues.append(issue("items_total_mismatch", "warning", "total", f"Line items sum to {s}, but total is {tot}"))
    elif data.get("invoice_number"):
        issues.append(issue("no_line_items", "info", "line_items", "No line items were extracted"))

    d = data.get("invoice_date")
    if d:
        try:
            dt = datetime.strptime(d, "%Y-%m-%d").date()
            if dt > date.today():
                issues.append(issue("future_date", "warning", "invoice_date", f"Invoice date {d} is in the future"))
            elif dt.year < 2000:
                issues.append(issue("implausible_date", "warning", "invoice_date", f"Invoice date {d} looks implausible"))
        except ValueError:
            issues.append(issue("invalid_date", "error", "invoice_date", f"'{d}' is not a valid YYYY-MM-DD date"))
    cur = data.get("currency")
    if cur and (not re.fullmatch(r"[A-Z]{3}", cur) or cur not in ISO_CURRENCIES):
        issues.append(issue("invalid_currency", "warning", "currency", f"'{cur}' is not a recognised ISO currency code"))
    return issues


def find_duplicates(db: Session, document_id: str, data: dict) -> list[dict]:
    """Same supplier + invoice number on another document => duplicate."""
    num, sup = data.get("invoice_number"), data.get("supplier_name")
    if not num:
        return []
    q = select(Invoice).where(Invoice.document_id != document_id, Invoice.invoice_number == num)
    out = []
    for other in db.scalars(q):
        same_sup = (other.supplier_name or "").strip().lower() == (sup or "").strip().lower()
        if same_sup or not sup or not other.supplier_name:
            same_total = other.total is not None and data.get("total") is not None and abs(other.total - float(data["total"])) < 0.01
            out.append(issue(
                "duplicate_invoice", "error", "invoice_number",
                f"Invoice '{num}' already exists in document {other.document_id}" + (" (same total)" if same_total else " (different total)"),
            ))
    return out
