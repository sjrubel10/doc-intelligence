## Large-document benchmark

Upload to finished (parse, split, extract, validate, store, semantic index), one invoice per page, one worker.

| Document | Pages | Size | Total time | Per page | Invoices found | Total correct | Number exact | Flagged for review |
|---|---|---|---|---|---|---|---|---|
| Digital PDF | 1000 | 0.6 MB | 99.1 s | 0.10 s | 1000 | 1000 | 1000 | 0 |
| Scanned PDF (OCR) | 30 | 1.4 MB | 101.5 s | 3.38 s | 30 | 30 | 0 | 30 |

A 1000-page **scanned** PDF was not run in full: at 3.38 s per page it would take about **56 minutes** (extrapolation). Progress is shown page by page.
