SAMPLE FILES - upload them all at once (drag the whole folder's files into the app).

File                                   Expected result
-------------------------------------  ---------------------------------------------------------------
01_clean_invoice.pdf                   Completed, no issues. Total 170.50 USD (3 line items).
02_total_mismatch.pdf                  Needs review: ERROR subtotal + tax != total (199.00 printed).
03_line_item_math_error.pdf            Needs review: ERROR line 1 (2 x 50 = 100, but 90 printed).
04_duplicate_of_01.pdf                 Needs review: ERROR duplicate_invoice (same supplier + INV-1001 as file 01).
05_missing_fields.pdf                  Needs review: ERROR invoice number missing; customer warning.
06_ambiguous_date_and_dollar.pdf       Date 03/04/2024 is NOT guessed (empty, "please verify"); "$" currency uncertain.
07_european_format.pdf                 Number RE-2024-0099, total 1487.50 EUR (read from "1.487,50"), German labels.
08_bangla_invoice.pdf                  Bangla labels and digits read: invoice 1001, total 8210 BDT.
09_amount_due_layout.pdf               Total 170.50 picked up from the "Amount Due" label.
10_scanned_invoice.png                 OCR used. Number SCAN-2001, total 170.50. OCR may miss a line, which is then flagged.
11_low_quality_photo.jpg               SCAN-2002. OCR on a small, noisy, tilted image; low-confidence warning is normal.
12_scanned_pdf_no_text_layer.pdf       SCAN-2003. PDF with only a picture: OCR used automatically. OCR can miss a row; then "line items sum != subtotal" is flagged (that is the safety net working).
13_invoice.xlsx                        Completed: XL-3001, total 156 EUR.
14_invoice.csv                         Completed: CSV-4001, total 32.40 GBP.
15a_pair_pdf.pdf + 15b_pair_...xlsx    Same invoice number on purpose, so 15b is flagged duplicate. Cross-verify tab: mismatch total 132 vs 135.
16_corrupted.pdf                       Failed with a clear message; "Reprocess" keeps failing (file is broken).
17_renamed_text_as_pdf.pdf             Failed: content does not match the extension.
18_password_protected.pdf              Failed: PDF is password-protected.
19_blank_page.pdf                      Needs review: nothing could be extracted, all fields missing.
20_not_supported.txt                   Rejected at upload: unsupported file type.

Other things to try: search "Globex" (keyword) and "invoice from a food supplier" (semantic), filters (status, supplier,
date, total), CSV/Excel export, "View original", editing a field or line item, Delete, Reprocess.
Regenerate with:  cd backend && .venv\Scripts\python scripts/make_samples.py

Compare files (menu "Compare files": first = 21, second = 22)
21_five_invoices_in_one.pdf   split into 5 invoices (CMP-001..005)
22_invoice_register.xlsx      split into 5 invoices; expected result: 3 matching, CMP-002 total differs,
                              CMP-004 only in the PDF, CMP-006 only in the register
