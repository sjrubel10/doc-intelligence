# AI prompts and AI-assisted development

## 1. AI used by the application at run time

Optional LLM extraction with Claude (model set by `claude_model` in `backend/app/config.py`). The output is constrained by
a JSON schema (`SCHEMA` in `backend/app/extraction.py`) and the document text is sent as `<document>…</document>`.
Semantic search uses ChromaDB's local default embedding model; OCR uses RapidOCR. System prompt, verbatim:

```text
You extract structured data from a single business invoice or receipt. The text may come from OCR, so it can contain errors.

Rules:
- Copy values exactly as written in the document. NEVER invent, infer, estimate or calculate a value that is not printed. If a field is absent, return null.
- If a value is present but you are not sure it is right (OCR noise, ambiguous label, two candidate values), return your best reading AND add the field name to uncertain_fields. If it is ambiguous enough that you cannot choose, return null and list it too.
- invoice_date: ISO format YYYY-MM-DD. If day/month order is ambiguous (e.g. 03/04/2024) return null and list the field as uncertain.
- Amounts: plain numbers, no currency symbols or thousands separators.
- currency: ISO 4217 code only when stated by a code or an unambiguous symbol. A bare "$" is ambiguous: return null and list currency as uncertain.
- subtotal / tax / total must be the amounts printed on the document, not sums you computed.
- line_items: one entry per printed line; use null for any cell that is not printed.
- If the text holds several invoices, extract only the first and add "multiple_invoices" to uncertain_fields.
Respond with JSON only.
```

## 2. AI-assisted development

This project was built with **Claude Code** (Anthropic's coding agent). The code, tests, sample and evaluation data,
and these documents were largely written by the AI, working from the candidate's instructions. The AI also ran the
tests, the browser checks and the measurements reported here.

Instructions given during development (summarised, translated from Bangla):

1. Continue the document-intelligence project and build the React frontend.
2. Keep the code clean and reusable and the interface friendly and well designed.
3. Finish the remaining items one by one; verify the AI key last.
4. Generate sample PDFs and images for testing; explain how to run it from git.
5. Better home page; light/dark theme, automatic with manual override.
6. Admin login.
7. Document list: load more, delete one, clear all; search through the API.
8. More professional landing page.
9. Remove Docker (the development machine cannot run it).
10. Check the work against the assignment and complete the missing tasks.

Examples of defects found by testing during the AI-assisted work and fixed: an OCR deadlock on first use, CSV rows
being dropped, table cells in digital PDFs separating labels from values, and a wrong request body in file comparison
that only the real-browser check caught.
