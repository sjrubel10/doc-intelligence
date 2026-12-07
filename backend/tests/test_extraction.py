import json
from types import SimpleNamespace

import pytest

from app import extraction
from tests.conftest import INVOICE


def test_rules_extract_all_fields():
    d, src, _ = extraction.extract_rules(INVOICE)
    assert src == "rules"
    assert d["invoice_number"] == "INV-1001" and d["invoice_date"] == "2024-03-15"
    assert d["supplier_name"] == "ACME Supplies Ltd" and d["customer_name"] == "Globex Corporation"
    assert (d["subtotal"], d["tax"], d["total"], d["currency"]) == (125.0, 12.5, 137.5, "USD")
    assert len(d["line_items"]) == 2 and d["line_items"][0]["amount"] == 100.0


def test_missing_fields_stay_null_not_invented():
    d, _, _ = extraction.extract_rules("Some random note\nthank you for your business")
    assert d["invoice_number"] is None and d["total"] is None and d["subtotal"] is None and d["tax"] is None


def test_ambiguous_date_is_not_guessed():
    d, _, _ = extraction.extract_rules("Invoice No: A1\nDate: 03/04/2024\nTotal: 5.00")
    assert d["invoice_date"] is None and "invoice_date" in d["uncertain_fields"]


def test_unambiguous_slash_date():
    d, _, _ = extraction.extract_rules("Invoice No: A1\nDate: 25/04/2024\nTotal: 5.00")
    assert d["invoice_date"] == "2024-04-25"


def test_dollar_sign_alone_is_uncertain_currency():
    d, _, _ = extraction.extract_rules("Invoice No: A1\nTotal: $5.00")
    assert d["currency"] is None and "currency" in d["uncertain_fields"]


def test_spreadsheet_style_text():
    d, _, _ = extraction.extract_rules("Invoice No | X-77\nSubtotal | 100.00\nTax | 5.00\nTotal | 105.00")
    assert d["invoice_number"] == "X-77" and d["total"] == 105.0


class FakeClient:
    def __init__(self, payload, stop="end_turn"):
        self.calls = []
        self.messages = SimpleNamespace(create=self._create)
        self.payload, self.stop = payload, stop

    def _create(self, **kw):
        self.calls.append(kw)
        return SimpleNamespace(stop_reason=self.stop, content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def test_claude_path_normalises_and_sends_schema():
    payload = {"invoice_number": " A-1 ", "invoice_date": "2024-01-02", "supplier_name": "S", "customer_name": None,
               "subtotal": "10.00", "tax": None, "total": 10, "currency": "usd", "line_items": [], "uncertain_fields": ["tax"]}
    fc = FakeClient(payload)
    d, src, _ = extraction.extract_claude("text", client=fc)
    assert src == "claude" and d["invoice_number"] == "A-1" and d["subtotal"] == 10.0 and d["currency"] == "USD"
    assert d["tax"] is None and d["uncertain_fields"] == ["tax"]
    assert fc.calls[0]["model"] == "claude-opus-5-5" and "format" in fc.calls[0]["output_config"]


def test_claude_refusal_raises():
    import pytest

    with pytest.raises(RuntimeError):
        extraction.extract_claude("x", client=FakeClient({}, stop="refusal"))


def test_claude_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(extraction.settings, "anthropic_api_key", "sk-test")
    monkeypatch.setattr(extraction, "extract_claude", lambda t: (_ for _ in ()).throw(ConnectionError("down")))
    d, src, notes = extraction.extract(INVOICE)
    assert src == "rules" and d["total"] == 137.5 and any("fallback" in n for n in notes)


LAYOUTS = [
    ("hash_and_amount_due", "Blue Sky Traders\nINVOICE #12345\nDate: 15/03/2024\nBill To: Orion Ltd\nSubtotal $15.00\nTax $1.50\nAmount Due $16.50",
     {"invoice_number": "12345", "invoice_date": "2024-03-15", "subtotal": 15.0, "tax": 1.5, "total": 16.5, "currency": None}),
    ("tax_invoice_heading_is_not_the_tax_line", "TAX INVOICE\nSupplier: Delta Foods\nTax Invoice No. A-2024/001\nDate of issue: March 15, 2024\nVAT 15%: 7.20\nGrand Total: BDT 55.20",
     {"invoice_number": "A-2024/001", "invoice_date": "2024-03-15", "tax": 7.2, "total": 55.2, "currency": "BDT"}),
    ("bangla_labels_and_digits", "ক্রয়ের চালান\nচালান নম্বর: ১০০১\nতারিখ: ১৫-০৩-২০২৪\nসরবরাহকারী: রহমান ট্রেডার্স\nক্রেতা: করিম এন্টারপ্রাইজ\nউপমোট: ১,০০০.০০\nভ্যাট: ১৫০.০০\nসর্বমোট: ১,১৫০.০০ ৳",
     {"invoice_number": "1001", "invoice_date": "2024-03-15", "supplier_name": "রহমান ট্রেডার্স", "subtotal": 1000.0, "tax": 150.0, "total": 1150.0, "currency": "BDT"}),
    ("european_number_format", "ACME GmbH\nInv. No: 2024-0099\nBilled to: Foo AG\nTotal due EUR 1.250,00",
     {"invoice_number": "2024-0099", "total": 1250.0, "currency": "EUR"}),
    ("receipt_with_unlabelled_date", "CORNER CAFE\nReceipt No 5521\n15 Mar 2024\nTotal 9.00",
     {"invoice_number": "5521", "invoice_date": "2024-03-15", "total": 9.0}),
]


@pytest.mark.parametrize("name,text,expected", LAYOUTS, ids=[x[0] for x in LAYOUTS])
def test_real_world_layouts(name, text, expected):
    data, _, _ = extraction.extract_rules(text)
    assert {k: data[k] for k in expected} == expected


def test_unlabelled_date_is_flagged_and_ambiguous_date_is_not_guessed():
    data, _, _ = extraction.extract_rules("CAFE\nReceipt No 1\n15 Mar 2024\nTotal 9.00")
    assert "invoice_date" in data["uncertain_fields"]
    data, _, _ = extraction.extract_rules("ACME\nInvoice No: 7\nInvoice date 03.04.2024\nTotal 9.00")
    assert data["invoice_date"] is None and "invoice_date" in data["uncertain_fields"]


def test_german_invoice_number_label():
    data, _, _ = extraction.extract_rules("Meyer GmbH\nRechnung Nr: RE-2024-0099\nTotal EUR 1.487,50")
    assert data["invoice_number"] == "RE-2024-0099" and data["total"] == 1487.5


def test_row_without_quantity_keeps_quantity_null():
    """OCR can drop a lone digit; the row is kept, the missing quantity is not invented."""
    data, _, _ = extraction.extract_rules("Shop\nInvoice No: A1\nWidget B  25.00  25.00\nService fee  3  10.00  30.00\nSubtotal  55.00\nTotal  55.00")
    assert [(i["description"], i["quantity"], i["amount"]) for i in data["line_items"]] == [("Widget B", None, 25.0), ("Service fee", 3.0, 30.0)]


def test_foreign_tax_labels():
    data, _, _ = extraction.extract_rules("MwSt 19%  237,50\nTotal EUR 1.487,50")
    assert data["tax"] == 237.5


def test_total_and_tax_lines_are_never_line_items():
    data, _, _ = extraction.extract_rules("Subtotal  100.00  100.00\nTax  10.00  10.00\nAmount Due  110.00  110.00\nTotal  110.00")
    assert data["line_items"] == []


def test_common_label_synonyms():
    data = extraction.extract_rules("Document No: D-55\nDated: 05-Mar-2024\nBuyer: Shapla Enterprise\nNet Amount 100.00\nTotal 100.00")[0]
    assert (data["invoice_number"], data["invoice_date"], data["customer_name"], data["subtotal"]) == ("D-55", "2024-03-05", "Shapla Enterprise", 100.0)


def test_ref_is_used_but_flagged():
    data = extraction.extract_rules("Ref: PO-991\nTotal 10.00")[0]
    assert data["invoice_number"] == "PO-991" and "invoice_number" in data["uncertain_fields"]
