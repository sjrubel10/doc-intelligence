"""Compare extracted invoices: a handful of chosen documents, or two whole files matched by invoice number."""
from __future__ import annotations

import re

HEADER_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")


def _norm(v):
    return round(float(v), 2) if isinstance(v, (int, float)) else str(v).strip().lower()


def _items_sum(data: dict) -> float | None:
    amounts = [i["amount"] for i in data.get("line_items", []) if i.get("amount") is not None]
    return round(sum(amounts), 2) if amounts else None


def compare(docs: list[tuple[str, dict]]) -> tuple[list[str], list[dict]]:
    """(matched fields, mismatches) for [(document id, invoice data), ...]. A missing value is not a mismatch."""
    matched, mismatches = [], []
    for field in (*HEADER_FIELDS, "line_items_sum"):
        values = [(i, _items_sum(d) if field == "line_items_sum" else d.get(field)) for i, d in docs]
        known = {_norm(v) for _, v in values if v is not None}
        if len(known) > 1:
            mismatches.append({"field": field, "values": [{"document_id": i, "value": v} for i, v in values]})
        elif known and field != "line_items_sum":
            matched.append(field)
    return matched, mismatches


def _key(number: str) -> str:
    return re.sub(r"[\s\-_/.#]", "", number).upper()


def compare_files(left: list[tuple[str, dict]], right: list[tuple[str, dict]]) -> dict:
    """Pair the invoices of two files by invoice number (ignoring spaces, dashes and case)."""
    def index(side):
        by_number: dict[str, tuple[str, dict]] = {}
        unnumbered, repeated = [], []
        for doc_id, data in side:
            number = data.get("invoice_number")
            if not number:
                unnumbered.append(doc_id)
            elif _key(number) in by_number:
                repeated.append(number)
            else:
                by_number[_key(number)] = (doc_id, data)
        return by_number, unnumbered, repeated

    a, a_blank, a_rep = index(left)
    b, b_blank, b_rep = index(right)
    matched, different = 0, []
    for key in a.keys() & b.keys():
        _, mismatches = compare([a[key], b[key]])
        mismatches = [m for m in mismatches if m["field"] != "invoice_number"]  # same number, different spacing
        if mismatches:
            different.append({
                "invoice_number": a[key][1]["invoice_number"], "left_id": a[key][0], "right_id": b[key][0],
                "fields": [{"field": m["field"], "left": m["values"][0]["value"], "right": m["values"][1]["value"]} for m in mismatches],
            })
        else:
            matched += 1

    def only(mine, other):
        return sorted(({"invoice_number": d["invoice_number"], "document_id": i, "total": d.get("total")} for k, (i, d) in mine.items() if k not in other), key=lambda x: x["invoice_number"])

    result = {
        "matched": matched, "different": sorted(different, key=lambda x: x["invoice_number"]),
        "only_left": only(a, b), "only_right": only(b, a),
        "unnumbered": {"left": len(a_blank), "right": len(b_blank)}, "repeated": {"left": a_rep, "right": b_rep},
    }
    result["consistent"] = not (different or result["only_left"] or result["only_right"] or a_blank or b_blank or a_rep or b_rep)
    return result
