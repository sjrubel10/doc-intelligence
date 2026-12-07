"""Background processing: parse -> extract -> validate -> index."""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import delete, select

from . import extraction, parsers, search, validation
from .config import settings
from .db import SessionLocal
from .models import Document, Invoice, ProcessingEvent, ValidationIssue

log = logging.getLogger(__name__)
_executor = ThreadPoolExecutor(max_workers=settings.workers, thread_name_prefix="doc-worker")


def enqueue(doc_id: str):
    if settings.inline_jobs:
        process_document(doc_id)
    else:
        _executor.submit(process_document, doc_id)


def requeue_stuck():
    """On startup: anything left queued/processing by a crash goes back in the queue."""
    with SessionLocal() as db:
        ids = db.scalars(select(Document.id).where(Document.status.in_(["queued", "processing"]))).all()
    for i in ids:
        enqueue(i)
    return len(ids)


def _event(db, doc_id, stage, msg=None):
    db.add(ProcessingEvent(document_id=doc_id, stage=stage, message=msg))
    db.commit()


def save_invoice(db, doc: Document, data: dict, source: str, corrected: bool = False):
    inv = doc.invoice
    fields = dict(
        data=data, uncertain_fields=data.get("uncertain_fields", []), source=source, corrected=corrected or (inv.corrected if inv else False),
        invoice_number=data.get("invoice_number"), supplier_name=data.get("supplier_name"), customer_name=data.get("customer_name"),
        invoice_date=data.get("invoice_date"), total=data.get("total"), currency=data.get("currency"),
    )
    if inv is None:
        inv = Invoice(document_id=doc.id, **fields)
        db.add(inv)
        doc.invoice = inv
    else:
        for k, v in fields.items():
            setattr(inv, k, v)


def run_validation(db, doc: Document, extra: list[dict] | None = None):
    data = doc.invoice.data
    issues = validation.validate(data) + validation.find_duplicates(db, doc.id, data) + (extra or [])
    db.execute(delete(ValidationIssue).where(ValidationIssue.document_id == doc.id))
    for i in issues:
        db.add(ValidationIssue(document_id=doc.id, **i))
    flagged = any(i["severity"] in ("error", "warning") for i in issues)
    doc.status = "needs_review" if flagged else "completed"
    db.commit()
    return issues


def process_document(doc_id: str):
    t0 = time.perf_counter()
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc is None:
            return
        doc.status, doc.error = "processing", None
        doc.attempts += 1
        db.commit()
        try:
            _event(db, doc_id, "parse", f"attempt {doc.attempts}")
            parsed = parsers.parse(Path(doc.stored_path), doc.filename)
            doc.file_type, doc.page_count, doc.ocr_used, doc.extracted_text = parsed.kind, parsed.pages, parsed.ocr_used, parsed.text
            db.commit()
            _event(db, doc_id, "parse_done", f"{parsed.pages} page(s), ocr={parsed.ocr_used}" + (f"; {'; '.join(parsed.warnings[:5])}" if parsed.warnings else ""))

            if not parsed.text.strip():
                raise parsers.ParseError("No text could be extracted from the document")

            data, source, notes = extraction.extract(parsed.text)
            save_invoice(db, doc, data, source)
            db.commit()
            _event(db, doc_id, "extract_done", f"source={source}")

            extra = [validation.issue("processing_warning", "warning", None, w) for w in parsed.warnings + notes]
            issues = run_validation(db, doc, extra)
            _event(db, doc_id, "validate_done", f"{len(issues)} issue(s) -> {doc.status}")

            ok = search.index_document(doc.id, parsed.text, {"filename": doc.filename, "supplier": data.get("supplier_name"), "invoice_number": data.get("invoice_number")})
            if not ok:
                _event(db, doc_id, "index_skipped", "semantic index unavailable")
        except parsers.ParseError as e:
            _fail(db, doc, f"{e}")
        except Exception as e:
            log.exception("processing %s failed", doc_id)
            _fail(db, doc, f"Unexpected error: {type(e).__name__}: {e}")
        finally:
            try:
                doc.processing_ms = int((time.perf_counter() - t0) * 1000)
                db.commit()
            except Exception:  # the row is gone (document deleted mid-processing)
                db.rollback()


def _fail(db, doc: Document, msg: str):
    db.rollback()
    doc = db.get(Document, doc.id)
    if doc is None:  # deleted while it was being processed
        return
    doc.status, doc.error = "failed", msg[:2000]
    db.commit()
    _event(db, doc.id, "failed", msg[:500])
