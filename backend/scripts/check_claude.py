"""One-off smoke test of the real Claude extraction path (needs ANTHROPIC_API_KEY in backend/.env).

    cd backend && .venv\Scripts\python scripts/check_claude.py

Runs a few invoices through Claude and through the rule-based extractor, then prints both side by side
with the differences, the token usage and whether the output passed validation.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import extraction, validation  # noqa: E402
from app.config import settings  # noqa: E402

SAMPLES = {
    "plain": "ACME Supplies Ltd\nInvoice No: INV-1001\nInvoice Date: 2024-03-15\nFrom: ACME Supplies Ltd\nBill To: Globex Corporation\nCurrency: USD\nWidget A   2   50.00   100.00\nWidget B   1   25.00   25.00\nSubtotal: 125.00\nTax (10%): 12.50\nTotal: 137.50",
    "ambiguous date and bare $": "Blue Sky Traders\nINVOICE #12345\nDate: 03/04/2024\nBill To: Orion Ltd\nPen 10 $1.50 $15.00\nSubtotal $15.00\nTax $1.50\nTotal $16.50",
    "bangla": "চালান নম্বর: ১০০১\nতারিখ: ১৫-০৩-২০২৪\nসরবরাহকারী: রহমান ট্রেডার্স\nক্রেতা: করিম এন্টারপ্রাইজ\nউপমোট: ১,০০০.০০\nভ্যাট: ১৫০.০০\nসর্বমোট: ১,১৫০.০০ ৳",
    "missing fields (must stay null)": "Receipt\nCoffee 3.50\nThank you!",
}
KEYS = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total", "currency")

if not settings.anthropic_api_key:
    sys.exit("ANTHROPIC_API_KEY is empty - put it in backend/.env first.")
print(f"model: {settings.claude_model}\n")
for name, text in SAMPLES.items():
    print(f"=== {name}")
    try:
        claude, _, _ = extraction.extract_claude(text)
    except Exception as e:  # noqa: BLE001 - this is a diagnostic script
        print(f"  Claude FAILED: {type(e).__name__}: {e}\n")
        continue
    rules, _, _ = extraction.extract_rules(text)
    for k in KEYS:
        mark = "  " if claude[k] == rules[k] else "≠ "
        print(f"  {mark}{k:15} claude={claude[k]!r:28} rules={rules[k]!r}")
    print(f"  line items: claude={len(claude['line_items'])} rules={len(rules['line_items'])}; uncertain={claude['uncertain_fields']}")
    issues = validation.validate(claude)
    print(f"  validation: {[i['code'] for i in issues] or 'clean'}\n")
