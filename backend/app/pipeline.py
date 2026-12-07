"""Background processing: parse -> extract -> validate -> index."""
from __future__ import annotations

import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from sqlalchemy import delete, select

from . import extraction, parsers, search, splitting, validation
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
        rows = db.execute(select(Document.id, Document.batch_id).where(Document.status.in_(["queued", "processing"]))).all()
    ids = {r.id for r in rows}
    todo = [r.id for r in rows if r.batch_id in (None, r.id) or r.batch_id not in ids]  # part 1 redoes its siblings
    for i in todo:
        enqueue(i)
    return len(todo)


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
        doc.status, doc.error, doc.pages_done = "processing", None, None
        doc.attempts += 1
        db.commit()
        try:
            _event(db, doc_id, "parse", f"attempt {doc.attempts}")
            parsed = parsers.parse(Path(doc.stored_path), doc.filename, on_page=_progress(db, doc))
            doc.file_type, doc.page_count, doc.ocr_used = parsed.kind, parsed.pages, parsed.ocr_used
            db.commit()
            _event(db, doc_id, "parse_done", f"{parsed.pages} page(s), ocr={parsed.ocr_used}" + (f"; {'; '.join(parsed.warnings[:5])}" if parsed.warnings else ""))
            if not parsed.text.strip():
                raise parsers.ParseError("No text could be extracted from the document")
            _extract_all(db, doc, parsed)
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


def _progress(db, doc: Document):
    def on_page(done: int, total: int):
        if total > 10 and (done % max(1, total // 100) == 0 or done == total):
            doc.pages_done, doc.page_count = done, total
            db.commit()

    return on_page


def _extract_all(db, doc: Document, parsed: parsers.Parsed):
    """Split the file into invoices and process each. Part 1 owns the file; a later part only redoes itself."""
    segments = splitting.split(parsed)
    if doc.part and doc.part > 1:
        if doc.part > len(segments):
            raise parsers.ParseError("This invoice is no longer found in the source file")
        targets = [(doc, segments[doc.part - 1])]
    else:
        targets = list(zip(_parts(db, doc, segments), segments))

    # AI calls are slow and independent, so they run side by side; database work stays on this thread.
    with ThreadPoolExecutor(max_workers=settings.llm_parallel if settings.anthropic_api_key else 1) as pool:
        results = pool.map(lambda s: (s.data, "table", []) if s.data else extraction.extract(s.text), [s for _, s in targets])
        indexed = []
        # Part 1 is finished last: while it says "processing", a restart will redo the whole file.
        for (target, segment), (data, source, notes) in reversed(list(zip(targets, results))):
            target.extracted_text = segment.text
            if parsed.ocr_used:
                _flag_ocr_lookalikes(data)
            save_invoice(db, target, data, source)
            db.commit()
            _event(db, target.id, "extract_done", f"source={source}")
            file_warnings = parsed.warnings if target is doc else []
            extra = [validation.issue("processing_warning", "warning", None, w) for w in file_warnings + notes]
            issues = run_validation(db, target, extra)
            _event(db, target.id, "validate_done", f"{len(issues)} issue(s) -> {target.status}")
            indexed.append((target.id, segment.text, {"filename": target.filename, "supplier": data.get("supplier_name"), "invoice_number": data.get("invoice_number")}))

    if len(targets) > 1:
        _event(db, doc.id, "split_done", f"{len(targets)} invoices found in this file")
    if not search.index_documents(indexed):
        _event(db, doc.id, "index_skipped", "semantic index unavailable")


def _flag_ocr_lookalikes(data: dict):
    """OCR confuses I / l / 1. A lowercase "l" among capitals ("BlG-7") is almost certainly such a slip: ask a human."""
    number = data.get("invoice_number") or ""
    if re.search(r"[A-Z]l|l[A-Z]", number) and "invoice_number" not in data["uncertain_fields"]:
        data["uncertain_fields"] = [*data["uncertain_fields"], "invoice_number"]


def _parts(db, doc: Document, segments) -> list[Document]:
    """The documents for each segment of `doc`'s file, creating, reusing or removing siblings as needed."""
    old = {d.part: d for d in db.scalars(select(Document).where(Document.batch_id == doc.id, Document.id != doc.id))}
    many = len(segments) > 1
    doc.batch_id, doc.part, doc.part_label = (doc.id, 1, segments[0].label) if many else (None, None, None)
    out = [doc]
    for number, segment in enumerate(segments[1:], start=2):
        sibling = old.pop(number, None) or Document(
            filename=doc.filename, stored_path=doc.stored_path, size_bytes=doc.size_bytes, sha256=doc.sha256, created_at=doc.created_at, attempts=1,
        )
        sibling.batch_id, sibling.part, sibling.part_label, sibling.status, sibling.error = doc.id, number, segment.label, "processing", None
        sibling.file_type, sibling.page_count, sibling.ocr_used = doc.file_type, doc.page_count, doc.ocr_used
        db.add(sibling)
        out.append(sibling)
    for surplus in old.values():
        search.remove_document(surplus.id)
        db.delete(surplus)
    db.commit()
    return out


def _fail(db, doc: Document, msg: str):
    db.rollback()
    doc = db.get(Document, doc.id)
    if doc is None:  # deleted while it was being processed
        return
    doc.status, doc.error = "failed", msg[:2000]
    for sibling in db.scalars(select(Document).where(Document.batch_id == doc.id, Document.status == "processing")):
        sibling.status, sibling.error = "failed", msg[:2000]
    db.commit()
    _event(db, doc.id, "failed", msg[:500])
