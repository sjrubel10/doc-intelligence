# Recording script (about 6 minutes)

Before recording: start both servers, empty the list (Clear all), open http://localhost:3000 signed out.
Record with Windows Game Bar (Win+Alt+R) or OBS.

| Time | Do | Say |
|---|---|---|
| 0:00 | Landing page, sign in | what the system does; admin login |
| 0:30 | Drag `sample-invoices` 01-03, 10, 13, 14 into the box | background processing, live status |
| 1:15 | Open 01 | extracted fields, line items, history, view original |
| 2:00 | Open 02, fix the total, save | validation flags it; correction re-validates |
| 2:45 | Upload 04, then 16 | duplicate detection; corrupted file fails with a clear reason, retry |
| 3:15 | Upload 21 and 22 | one file with many invoices is split; Excel register read from cells |
| 3:45 | Compare files: 21 vs 22 | 3 match, CMP-002 differs, CMP-004 and CMP-006 missing on one side |
| 4:30 | Keyword search, filters, Semantic, Export | search and export |
| 5:00 | Show docs/EVALUATION.md | measured accuracy, blind vs improved run, 1000-page benchmark |
| 5:30 | Terminal: `pytest -q`, `npm test` | tests; limits and next steps |
