"""Invoice field extraction. Claude when an API key is set, rule-based otherwise.

Both return the same shape. Missing/uncertain values are null and listed in
`uncertain_fields`; nothing is ever guessed or computed to fill a gap.
"""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .config import settings

log = logging.getLogger(__name__)

FIELDS = ["invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency", "line_items"]

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": FIELDS + ["uncertain_fields"],
    "properties": {
        "invoice_number": {"type": ["string", "null"]},
        "invoice_date": {"type": ["string", "null"], "description": "ISO YYYY-MM-DD"},
        "supplier_name": {"type": ["string", "null"]},
        "customer_name": {"type": ["string", "null"]},
        "subtotal": {"type": ["number", "null"]},
        "tax": {"type": ["number", "null"]},
        "total": {"type": ["number", "null"]},
        "currency": {"type": ["string", "null"], "description": "ISO 4217 code"},
        "line_items": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["description", "quantity", "unit_price", "amount"],
                "properties": {
                    "description": {"type": ["string", "null"]},
                    "quantity": {"type": ["number", "null"]},
                    "unit_price": {"type": ["number", "null"]},
                    "amount": {"type": ["number", "null"]},
                },
            },
        },
        "uncertain_fields": {"type": "array", "items": {"type": "string"}},
    },
}

SYSTEM_PROMPT = """You extract structured data from a single business invoice or receipt. The text may come from OCR, so it can contain errors.

Rules:
- Copy values exactly as written in the document. NEVER invent, infer, estimate or calculate a value that is not printed. If a field is absent, return null.
- If a value is present but you are not sure it is right (OCR noise, ambiguous label, two candidate values), return your best reading AND add the field name to uncertain_fields. If it is ambiguous enough that you cannot choose, return null and list it too.
- invoice_date: ISO format YYYY-MM-DD. If day/month order is ambiguous (e.g. 03/04/2024) return null and list the field as uncertain.
- Amounts: plain numbers, no currency symbols or thousands separators.
- currency: ISO 4217 code only when stated by a code or an unambiguous symbol. A bare "$" is ambiguous: return null and list currency as uncertain.
- subtotal / tax / total must be the amounts printed on the document, not sums you computed.
- line_items: one entry per printed line; use null for any cell that is not printed.
- If the text holds several invoices, extract only the first and add "multiple_invoices" to uncertain_fields.
Respond with JSON only."""


class ExtractionResult(dict):
    pass


def extract(text: str) -> tuple[dict, str, list[str]]:
    """Returns (data, source, notes)."""
    if settings.anthropic_api_key:
        try:
            return extract_claude(text)
        except Exception as e:  # network, refusal, bad JSON ... -> degrade, flag
            log.warning("Claude extraction failed (%s); using rule-based fallback", e)
            data, src, notes = extract_rules(text)
            return data, src, notes + [f"Claude extraction failed ({type(e).__name__}); rule-based fallback used"]
    return extract_rules(text)


# ---------------------------------------------------------------- Claude
def extract_claude(text: str, client=None) -> tuple[dict, str, list[str]]:
    import anthropic

    notes = []
    if len(text) > settings.max_llm_chars:
        text = text[: settings.max_llm_chars]
        notes.append(f"Document text exceeded {settings.max_llm_chars} chars and was truncated for AI extraction")
    client = client or anthropic.Anthropic(api_key=settings.anthropic_api_key)
    resp = client.messages.create(
        model=settings.claude_model,
        max_tokens=16000,
        system=SYSTEM_PROMPT,
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": f"<document>\n{text}\n</document>"}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("model refused the request")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("model output truncated")
    raw = next((b.text for b in resp.content if b.type == "text"), "")
    return normalize(json.loads(raw)), "claude", notes


# ---------------------------------------------------------------- rules
_MONEY = r"(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2}|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)(?![\d])"
_CODES = r"\b(USD|EUR|GBP|BDT|INR|AUD|CAD|JPY|CNY|AED|SGD|CHF|SAR|MYR)\b"
_SYMBOLS = {"€": "EUR", "£": "GBP", "৳": "BDT", "₹": "INR"}


_BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _clean(text: str) -> str:
    return re.sub(r"[ \t]*\|[ \t]*", "  ", text.translate(_BN_DIGITS))


def _last_money(line: str) -> float | None:
    m = re.findall(_MONEY, line)
    return to_number(m[-1]) if m else None


def _find_amount(lines, pattern, exclude=None, last=False) -> float | None:
    """Amount on the first (or last) line matching `pattern` that actually carries a number, so a heading
    such as "TAX INVOICE" is skipped in favour of "VAT 15%: 7.20"."""
    hits = [l for l in lines if re.search(pattern, l, re.I) and not (exclude and re.search(exclude, l, re.I))]
    for l in reversed(hits) if last else hits:
        v = _last_money(l)
        if v is not None:
            return v
    return None


def parse_date(s: str) -> tuple[str | None, bool]:
    """Returns (iso, ambiguous)."""
    s = s.strip().rstrip(".")
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d %b %Y", "%d %B %Y", "%d-%b-%Y", "%d-%B-%Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d"), False
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})", s)
    if m:
        a, b, y = int(m[1]), int(m[2]), int(m[3])
        y = y + 2000 if y < 100 else y
        if a > 12 and b <= 12:
            d, mo = a, b
        elif b > 12 and a <= 12:
            d, mo = b, a
        elif a == b:
            d, mo = a, b
        else:
            return None, True  # 03/04/2024: cannot know -> do not guess
        try:
            return datetime(y, mo, d).strftime("%Y-%m-%d"), False
        except ValueError:
            return None, False
    return None, False


_NUMBER_RE = re.compile(r"(?:invoice|inv|receipt|bill|document|rechnung(?:s)?|facture|factura|fattura|চালান)\s*\.?\s*(?:no\.?|nr\.?|number|nummer|num|n[°º]|#|নম্বর|নং)\s*[:#.]?\s*([A-Za-z0-9][A-Za-z0-9\-/_.]{1,})", re.I)


def find_invoice_number(text: str) -> str | None:
    m = _NUMBER_RE.search(_clean(text))
    return m[1].rstrip(".") if m else None


def extract_rules(text: str) -> tuple[dict, str, list[str]]:
    text = _clean(text)
    lines = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("---")]
    uncertain: list[str] = []
    out: dict = {k: None for k in FIELDS}
    out["line_items"] = []

    out["invoice_number"] = find_invoice_number(text)
    if out["invoice_number"] is None:  # "Ref:" is often the invoice number, but may be an order reference: flag it
        m = re.search(r"^\s*ref(?:erence)?\.?\s*(?:no\.?|#)?\s*:\s*([A-Za-z0-9\-/_.]*\d[A-Za-z0-9\-/_.]*)", text, re.I | re.M)
        if m:
            out["invoice_number"] = m[1].rstrip(".")
            uncertain.append("invoice_number")

    m = re.search(r"(?:(?:invoice|bill)\s*)?(?:date(?:d|\s+of\s+issue)?|তারিখ)\s*[:]?\s*([0-9]{4}[-/][0-9]{1,2}[-/][0-9]{1,2}|[0-9]{1,2}[/.\-][0-9]{1,2}[/.\-][0-9]{2,4}|[0-9]{1,2}[ \-][A-Za-z]{3,9}[ \-][0-9]{4}|[A-Za-z]{3,9}\.? [0-9]{1,2},? [0-9]{4})", text, re.I)
    if m:
        iso, ambiguous = parse_date(m[1])
        out["invoice_date"] = iso
        if iso is None:
            uncertain.append("invoice_date")
    else:  # unlabelled date (typical on receipts): only an unambiguous format is accepted, and it is flagged
        m = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]{3,9} \d{4})\b", text)
        iso = parse_date(m[1])[0] if m else None
        out["invoice_date"] = iso
        if iso:
            uncertain.append("invoice_date")

    def party(labels):
        for i, l in enumerate(lines):
            mm = re.match(rf"(?:{labels})\s*[:\-]?\s*(.*)$", l, re.I)
            if mm:
                val = mm[1].strip() or (lines[i + 1] if i + 1 < len(lines) else "")
                return val or None
        return None

    out["supplier_name"] = party(r"from|supplier|vendor|seller|সরবরাহকারী|বিক্রেতা|প্রেরক")
    if out["supplier_name"] is None and lines and not re.search(r"invoice|receipt|bill|চালান|রসিদ|মেমো", lines[0], re.I):
        out["supplier_name"] = lines[0]  # letterhead guess -> flagged
        uncertain.append("supplier_name")
    out["customer_name"] = party(r"bill(?:ed)? to|customer|sold to|client|buyer|ক্রেতা|গ্রাহক")

    out["subtotal"] = _find_amount(lines, r"sub\s*-?\s*total|net amount|উপমোট|সাব\s*টোটাল")
    out["tax"] = _find_amount(lines, r"\b(tax|vat|gst|mwst|ust|tva|iva)\b|ভ্যাট|ট্যাক্স|কর\b", exclude=r"sub\s*-?\s*total|tax\s+invoice|উপমোট")
    out["total"] = _find_amount(
        lines,
        r"(?<![A-Za-z\-])total\b|(?:amount|balance)\s+(?:due|payable)|সর্বমোট|(?<!উপ)মোট",
        exclude=r"sub\s*-?\s*total|total\s*tax|উপমোট",
        last=True,
    )

    m = re.search(_CODES, text)
    if m:
        out["currency"] = m[1]
    else:
        for sym, code in _SYMBOLS.items():
            if sym in text:
                out["currency"] = code
                break
        else:
            if "$" in text:
                uncertain.append("currency")  # $ could be USD/CAD/AUD...

    item_re = re.compile(rf"^(.+?)\s+(\d+(?:\.\d+)?)\s+[^\d\s]?{_MONEY}\s+[^\d\s]?{_MONEY}$")
    # Same row without a quantity: OCR sometimes drops a lone digit. The quantity stays null - never guessed.
    no_qty_re = re.compile(rf"^([^\d\n]*[^\W\d_][^\n]*?)\s+[^\d\s]?{_MONEY}\s+[^\d\s]?{_MONEY}$")
    not_item = r"total|tax|vat|gst|mwst|sub|due|balance|মোট|ভ্যাট"
    for l in lines:
        mm = item_re.match(l)
        if mm and not re.search(not_item, mm[1], re.I):
            out["line_items"].append({"description": mm[1].strip(), "quantity": to_number(mm[2]), "unit_price": to_number(mm[3]), "amount": to_number(mm[4])})
            continue
        mm = no_qty_re.match(l)
        if mm and not re.search(not_item, mm[1], re.I):
            out["line_items"].append({"description": mm[1].strip(), "quantity": None, "unit_price": to_number(mm[2]), "amount": to_number(mm[3])})

    out["uncertain_fields"] = uncertain
    return normalize(out), "rules", []


# ---------------------------------------------------------------- shared
def to_number(v) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = re.sub(r"^[^\d\-]+", "", str(v).strip().translate(_BN_DIGITS))
    if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})+,\d{1,2}|-?\d+,\d{1,2}", s):  # 1.250,00 / 1250,00 -> decimal comma
        s = s.replace(".", "").replace(",", ".")
    s = s.replace(",", "")
    try:
        return float(Decimal(s))
    except (InvalidOperation, ValueError):
        return None


def normalize(d: dict) -> dict:
    out = {k: d.get(k) for k in FIELDS}
    for k in ("subtotal", "tax", "total"):
        out[k] = to_number(out[k])
    for k in ("invoice_number", "supplier_name", "customer_name"):
        out[k] = (str(out[k]).strip() or None) if out[k] is not None else None
    cur = out["currency"]
    out["currency"] = cur.strip().upper() if isinstance(cur, str) and cur.strip() else None
    items = []
    for it in out["line_items"] or []:
        if isinstance(it, dict):
            items.append({
                "description": (str(it.get("description")).strip() if it.get("description") is not None else None),
                "quantity": to_number(it.get("quantity")),
                "unit_price": to_number(it.get("unit_price")),
                "amount": to_number(it.get("amount")),
            })
    out["line_items"] = items
    out["uncertain_fields"] = [f for f in dict.fromkeys(d.get("uncertain_fields") or []) if isinstance(f, str)]
    return out
