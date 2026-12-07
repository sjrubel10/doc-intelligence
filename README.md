# Document Intelligence

Upload invoices (PDF, scanned images, Excel, CSV) → text/OCR → structured fields → validation → search.

| Part | Path | Stack |
|------|------|-------|
| API | `backend/` | FastAPI, SQLAlchemy + Alembic, PyMuPDF, RapidOCR, ChromaDB, optional Claude |
| UI | `frontend/` | React 18 + Vite |
| Report (Bangla) | `docs/` | full documentation as PDF |
| Sample files | `sample-invoices/` | 20 invoices to try (clean, wrong, scanned, Bangla...); regenerate with `backend/scripts/make_samples.py` |

## What you need
| Need | Details |
|------|---------|
| **Python 3.12** | Tested on 3.12. Newer versions (3.13+) may lack prebuilt wheels for `onnxruntime`/`rapidocr`/`chromadb`. |
| **Node.js 20+** | For the React UI and its tests. |
| **Internet, first run only** | ChromaDB downloads a ~83 MB embedding model the first time a document is indexed. Offline, the app still works; semantic search falls back to keyword search. |
| **No database setup** | SQLite is created automatically (`backend/data/app.db`), migrations run at startup. PostgreSQL is optional (`DATABASE_URL`). |
| **No seed data** | The app starts empty. Test files are in [`sample-invoices/`](sample-invoices/README.txt) (committed, expected result listed for each). |
| **Login** | With the example `.env`: user `admin`, password `admin123` (see Design notes). |
| **`ANTHROPIC_API_KEY`** *(optional)* | Without it the app runs in **rules-only** mode (fully usable). With it, Claude does the extraction. |
| Edge or Chrome *(optional)* | Only to regenerate the sample files with `backend/scripts/make_samples.py`. |
| Docker *(optional)* | Alternative to the manual setup below. |

## Run locally (Windows; on Linux/macOS use `source .venv/bin/activate` and `cp`)
```bash
# backend  (http://localhost:8001 — port 8000 may be taken by XAMPP)
cd backend
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
.venv\Scripts\python -m uvicorn app.main:app --port 8001

# frontend (http://localhost:3000) — in a second terminal
cd frontend
copy .env.example .env      # VITE_API_URL=http://localhost:8001
npm install && npm run dev
```
Then open http://localhost:3000, drag all files from `sample-invoices/` into the upload box and compare with
`sample-invoices/README.txt`. The header badge shows "Rules-only mode" until `ANTHROPIC_API_KEY` is set in `backend/.env`
(restart the backend afterwards). To try the real Claude path: `cd backend && .venv\Scripts\python scripts\check_claude.py`.

## Run with Docker
```bash
docker compose up --build   # http://localhost:3000 (nginx serves the UI and proxies /api)
```
Data (uploads, DB, search index) is kept in the `docintel-data` volume.

## Tests
```bash
cd backend  && .venv\Scripts\python -m pytest -q    # API, parsing, OCR, extraction, validation, migrations
cd frontend && npm test
```

## Database changes
Schema is managed by Alembic: edit `app/models.py`, then
`python -m alembic revision --autogenerate -m "what changed"`. Migrations run automatically at startup;
a database created by an older version is adopted (stamped) rather than recreated.

## Design notes
- Light/dark: **Auto** by default (follows the device's day/night setting live); the switch in the header lets the user force Light or Dark, and the choice is remembered. Colours are CSS variables in `frontend/src/styles.css`; the theme is set before first paint, so there is no white flash.
- The summary cards above the list are filters: click "Needs review" to list only those documents.
- **Document list:** search is done by the server (typed text is sent to `GET /api/documents?q=…` after a short pause, or `/api/search` when *Semantic* is ticked). 20 rows are shown at first, *Load more* asks the server for the next 20. Each row has a delete button, and *Clear all* removes every document (files, extracted data, issues and search index) after typing `DELETE`. Both ask for confirmation first; the API's delete-all needs `?confirm=true`.
- Nothing is guessed: values not printed on the document stay `null`, doubtful ones are listed in `uncertain_fields` and shown for review.
- Background jobs run in-process (2 worker threads) and are re-queued after a crash. Run **one** backend process; to scale out, replace `pipeline.enqueue` with an external queue.
- **Admin login:** if `ADMIN_PASSWORD` is set (the example `.env` sets `admin` / `admin123`) the UI shows a sign-in page and the API needs a signed token (12 h). Password is stored only as an scrypt hash, wrong passwords are throttled (5 per 5 min), and the password can be changed inside the app (account menu). The account is created on first start; changing `.env` later does not overwrite it. **Change the example password for any real use.** Leave `ADMIN_PASSWORD` empty for an open local demo. `APP_API_KEY` (header `X-API-Key`) still works for scripts. One admin account, no roles.
