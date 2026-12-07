# AI-Powered Document Intelligence System

Upload invoices and receipts (digital or scanned PDF, JPG, PNG, TIFF, XLSX, XLS, CSV) → text / OCR → split into
invoices → structured JSON → validation → search, review, cross-verification and export.

| Document | What is in it |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | architecture diagram, database schema, API, design decisions, limits |
| [docs/EVALUATION.md](docs/EVALUATION.md) | measured accuracy, processing time, success / failure rate, 1000-page benchmark |
| [docs/TEST_RESULTS.txt](docs/TEST_RESULTS.txt) | output of the automated tests |
| [docs/AI_DISCLOSURE.md](docs/AI_DISCLOSURE.md) | AI prompts and disclosure of AI-assisted development |
| [sample-invoices/README.txt](sample-invoices/README.txt) | ready-made files with the expected result of each |

## Setup

**Needed:** Python 3.12 (3.13+ may lack wheels for the OCR / vector packages), Node.js 20+, and internet on the first
run (ChromaDB downloads a ~83 MB embedding model; offline, semantic search falls back to keyword search).
No database server: SQLite is created and migrated automatically. `ANTHROPIC_API_KEY` is optional.

```bash
# backend  (http://localhost:8001)            Linux/macOS: python3.12, source .venv/bin/activate, cp
cd backend
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m uvicorn app.main:app --port 8001

# frontend (http://localhost:3000)            second terminal
cd frontend
copy .env.example .env
npm install && npm run dev
```

Open http://localhost:3000 and sign in with `admin` / `admin123` (example value from `.env.example`: **change it** for
any real use; empty `ADMIN_PASSWORD` = no login). Interactive API docs: http://localhost:8001/docs.

**AI extraction:** put `ANTHROPIC_API_KEY=...` in `backend/.env` and restart. Without it a rule-based extractor is used
and the header shows "Rules-only mode". Check the AI path with `python scripts/check_claude.py`.

**PostgreSQL (optional):** `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/db` (not tested, see limits).

## Tests and evaluation

```bash
cd backend  && .venv\Scripts\python -m pytest -q
cd frontend && npm test
cd backend  && .venv\Scripts\python scripts\evaluate.py     # writes docs/EVALUATION.md
cd backend  && .venv\Scripts\python scripts\benchmark.py    # 1000-page PDF + scanned PDF
```

## Using it

1. Drop files in the upload box. A file holding many invoices (multi-page PDF, Excel/CSV register) becomes one entry per invoice.
2. Open an entry: fields, line items, validation errors, processing history, original file. Correct values and save.
3. **Compare files** matches two whole files by invoice number (PDF ↔ PDF, PDF ↔ Excel). **Compare documents** compares chosen entries.
4. Search by keyword (with filters) or by meaning (*Semantic*), and export the result as CSV or Excel.

---

## The assignment (as given)

# AI Engineer

**Project:** AI-Powered Document Intelligence System
**Submission Deadline:** 5 Days

## Scenario

A company receives thousands of business documents daily, financial data including invoices, receipts, scanned PDFs, images, Excel spreadsheets, and CSV files (Pdf pages are apporx 1000 pages). Employees manually extract invoice details, verify financial calculations, and enter the information into internal systems, pdf - pdf cross verification , pdf - excel cross verification.

This process is time-consuming and prone to errors. The company wants an AI-powered document intelligence system that automates document processing, extracts structured information, validates results, and makes the data searchable through an API and web interface.

## Assignment

**Task 1 — Document Processing**

Design and implement a system that accepts multiple PDF, JPG, PNG, TIFF, XLSX, XLS, and CSV files. Extract text from digital PDFs, use OCR for scanned documents and images, and parse structured spreadsheet data. Handle multi-page PDFs, multiple sheets, poor image quality, and corrupted files.

**Task 2 — AI Information Extraction**

Extract invoice number, invoice date, supplier name, customer name, subtotal, tax, total, currency, and line items. Return structured JSON and handle missing or uncertain information without inventing values.

**Task 3 — Data Validation**

Implement validation rules to identify missing fields, incorrect numeric values, duplicate invoices, and inconsistencies between subtotal, tax, line items, and total amount. Flag records requiring manual review.

**Task 4 — Backend API**

Build REST APIs for document uploads, processing status, extracted results, document search, manual corrections, and failed-job reprocessing. Use background processing for time-consuming OCR and AI operations.

**Task 5 — Database and Search**

Design a database to store document metadata, extracted text, structured results, validation errors, and processing history. Implement keyword-based filtering and semantic search.

**Task 6 — Frontend**

Build a simple React or Next.js interface where users can upload multiple documents, monitor processing progress, inspect extracted information, review validation errors, correct values, and search previously processed documents.

**Task 7 — Testing and Evaluation**

Write automated tests for document processing, OCR, spreadsheet parsing, AI extraction, validation, API endpoints, and failure scenarios. Evaluate the system using a labeled dataset and report actual extraction accuracy, processing time, document success rate, and failure rate.

## Technology Requirements

Suggested technologies include React/Next.js, Node.js/NestJS, Python-based OCR tools, pandas/openpyxl, an LLM API, PostgreSQL or MongoDB, Redis/BullMQ, and a vector database. Candidates may choose alternatives and explain their design decisions.

## Deliverables

Submit within five days:

1. Git repository containing the source code.
2. README and setup instructions.
3. Architecture diagram and database schema.
4. Working backend API and frontend.
5. PDF, image, Excel, and CSV processing pipelines.
6. Automated tests and test results.
7. Evaluation report with actual measured metrics.
8. Recorded walkthrough of the working application.
9. AI prompts and disclosure of AI-assisted development, where applicable.

The candidate should ensure smooth performance, high speed, scalability, reliability, and strong security.
