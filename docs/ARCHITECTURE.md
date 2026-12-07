# Architecture

```mermaid
flowchart LR
  U[Browser<br/>React + Vite] -- REST + token --> A[FastAPI]
  A --> DB[(SQLite / PostgreSQL)]
  A --> F[(Uploaded files)]
  A -- enqueue --> W[Background workers<br/>thread pool]
  W --> P{Parse}
  P -- digital PDF --> T[PyMuPDF]
  P -- scan / image --> O[RapidOCR]
  P -- XLSX / XLS / CSV --> S[pandas]
  T & O & S --> SP[Split into invoices]
  SP -- text --> E{Extract}
  SP -- register rows --> V
  E -- API key set --> L[Claude<br/>JSON schema]
  E -- otherwise / on error --> R[Rules]
  L & R --> V[Validate + duplicate check]
  V --> DB
  V --> C[(ChromaDB<br/>vector index)]
  A -- semantic search --> C
```

Status of a document: `queued → processing → completed | needs_review | failed`. Failed jobs can be retried one by one
or all at once; jobs interrupted by a restart are queued again.

## Database schema

```mermaid
erDiagram
  documents ||--o| invoices : has
  documents ||--o{ validation_issues : has
  documents ||--o{ processing_events : has
  documents {
    string id PK
    string filename
    string stored_path
    string file_type
    int size_bytes
    string sha256
    string status
    text error
    int page_count
    int pages_done "progress"
    bool ocr_used
    text extracted_text
    int attempts
    int processing_ms
    string batch_id "same for all invoices of one file"
    int part
    string part_label "e.g. pages 3-4"
    datetime created_at
    datetime updated_at
  }
  invoices {
    string id PK
    string document_id FK
    json data "full structured result"
    json uncertain_fields
    string source "claude, rules or table"
    bool corrected
    string invoice_number
    string supplier_name
    string customer_name
    string invoice_date
    float total
    string currency
  }
  validation_issues {
    int id PK
    string document_id FK
    string code
    string severity
    string field
    text message
    datetime created_at
  }
  processing_events {
    int id PK
    string document_id FK
    string stage
    text message
    datetime created_at
  }
  users {
    int id PK
    string username
    string password_hash "scrypt"
    datetime created_at
  }
```

Schema changes are Alembic migrations (`backend/migrations`), applied at startup.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/documents` | upload one or many files (202, processed in the background) |
| `GET /api/documents` | list, keyword search and filters |
| `GET /api/documents/{id}` · `/status` · `/file` | result and history · status · original file |
| `PATCH /api/documents/{id}/extraction` | manual correction (re-validated) |
| `POST /api/documents/{id}/reprocess` · `/reprocess-failed` | retry |
| `DELETE /api/documents/{id}` · `DELETE /api/documents?confirm=true` | delete one · all |
| `GET /api/search` | semantic or keyword search |
| `GET /api/files` · `POST /api/cross-verify/files` · `POST /api/cross-verify` | compare files · compare documents |
| `GET /api/export` · `GET /api/stats` · `GET /health` | CSV/Excel · counts · health |
| `POST /api/auth/login` · `GET /api/auth/me` · `POST /api/auth/change-password` | admin account |

## Design decisions

| Choice | Instead of | Why | Cost |
|---|---|---|---|
| Python / FastAPI | Node / NestJS | OCR, PDF and spreadsheet libraries are native to Python; one language for the backend | - |
| SQLite by default | PostgreSQL | zero setup for review; SQLAlchemy + Alembic keep PostgreSQL a config change | one writer at a time |
| In-process thread pool | Redis + BullMQ | no extra services; jobs are persisted as document status and re-queued after a crash | one backend process only |
| RapidOCR (ONNX) | Tesseract | installs with pip, no system packages | no Bangla recognition; may drop spaces |
| ChromaDB, local embeddings | hosted vector DB | no key, data stays on the machine | single node |
| Claude with a strict JSON schema, rules fallback | LLM only | usable without a key and when the API fails | rules know fewer layouts |
| One document per invoice (shared `batch_id`) | invoice list inside a document | review, correction, search, export and duplicate checks work unchanged | reprocessing one part re-reads the file |

**Never invent values:** a missing value stays `null`; doubtful ones are listed in `uncertain_fields` and the document is
flagged `needs_review`. Spreadsheet registers are read straight from cells, with no AI.

## Security

Admin login (scrypt hash, 12 h signed token, throttled), optional `X-API-Key` for scripts; server-chosen file names;
extension **and** content checks; upload size and image-pixel limits; ORM queries only; spreadsheet formula-injection
guard on export; CORS allow-list; delete-all needs explicit confirmation.
Not included: HTTPS (put a reverse proxy in front), roles / multiple users, virus scanning, encryption at rest. The token
is kept in `localStorage`. With an API key set, document text is sent to Anthropic.

## Scaling to thousands of documents a day

Measured throughput is in [EVALUATION.md](EVALUATION.md): digital files are fast, OCR is the bottleneck
(seconds per page, serialised in one process). The next steps would be PostgreSQL, an external queue (Redis) replacing
`pipeline.enqueue`, several OCR worker processes, and object storage for files.

## Known limits

- The Claude path is covered by tests with a stubbed client only until it is run with a real key.
- Two invoices on the same page are not separated; splitting relies on the printed invoice number.
- Upload limit 200 MB per file (`MAX_UPLOAD_MB`).
- Scanned Bangla is not recognised (digital Bangla PDFs are supported).
- PostgreSQL has not been tested.
