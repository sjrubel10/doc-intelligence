from __future__ import annotations

import hashlib
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from . import auth, crossverify, exports, extraction, pipeline, search
from .config import settings
from .db import SessionLocal, init_db
from .models import Document, Invoice
from .parsers import ALLOWED_EXT


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    auth.ensure_admin()
    pipeline.requeue_stuck()
    yield


app = FastAPI(title="Document Intelligence API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")], allow_methods=["*"], allow_headers=["*"])


def get_db():
    with SessionLocal() as db:
        yield db


api = APIRouter(prefix="/api", dependencies=[Depends(auth.require_auth)])


# ------------------------------------------------------------ serializers
def doc_summary(d: Document) -> dict:
    inv = d.invoice
    return {
        "id": d.id, "filename": d.filename, "file_type": d.file_type, "status": d.status, "error": d.error,
        "page_count": d.page_count, "ocr_used": d.ocr_used, "processing_ms": d.processing_ms, "attempts": d.attempts,
        "created_at": d.created_at, "updated_at": d.updated_at,
        "batch_id": d.batch_id, "part": d.part, "part_label": d.part_label, "pages_done": d.pages_done,
        "invoice_number": inv.invoice_number if inv else None, "supplier_name": inv.supplier_name if inv else None,
        "total": inv.total if inv else None, "currency": inv.currency if inv else None,
        "issue_count": len(d.issues),
    }


def doc_detail(d: Document) -> dict:
    out = doc_summary(d)
    out.update(
        extracted_text=d.extracted_text,
        invoice=({"data": d.invoice.data, "uncertain_fields": d.invoice.uncertain_fields, "source": d.invoice.source, "corrected": d.invoice.corrected} if d.invoice else None),
        issues=[{"id": i.id, "code": i.code, "severity": i.severity, "field": i.field, "message": i.message} for i in d.issues],
        history=[{"stage": e.stage, "message": e.message, "at": e.created_at} for e in d.events],
    )
    return out


def _get(db: Session, doc_id: str) -> Document:
    d = db.get(Document, doc_id)
    if not d:
        raise HTTPException(404, "Document not found")
    return d


# ------------------------------------------------------------ endpoints
@app.get("/health")
def health():
    return {"status": "ok", "llm": "claude" if settings.anthropic_api_key else "rules-only", "auth": auth.auth_mode()}


@api.post("/documents", status_code=202)
async def upload(files: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    if not files:
        raise HTTPException(400, "No files")
    limit = settings.max_upload_mb * 1024 * 1024
    results = []
    for f in files:
        name = Path(f.filename or "file").name[:200]
        ext = Path(name).suffix.lower()
        if ext not in ALLOWED_EXT:
            results.append({"filename": name, "error": f"Unsupported type '{ext}'"})
            continue
        doc_id = uuid.uuid4().hex
        dest = settings.data_dir / "uploads" / f"{doc_id}{ext}"  # never use the client's path
        h, size = hashlib.sha256(), 0
        with dest.open("wb") as out:
            while chunk := await f.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    break
                h.update(chunk)
                out.write(chunk)
        if size > limit:
            dest.unlink(missing_ok=True)
            results.append({"filename": name, "error": f"File exceeds {settings.max_upload_mb} MB"})
            continue
        doc = Document(id=doc_id, filename=name, stored_path=str(dest), size_bytes=size, sha256=h.hexdigest())
        db.add(doc)
        db.commit()
        pipeline.enqueue(doc_id)
        results.append({"id": doc_id, "filename": name, "status": "queued"})
    return {"documents": results}


def _filtered(q, status, supplier, file_type, date_from, date_to, min_total, max_total, needs_review):
    """One place that builds the document filter, shared by the list and export endpoints."""
    stmt = select(Document).outerjoin(Invoice)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(or_(Document.filename.ilike(like), Document.extracted_text.ilike(like), Invoice.invoice_number.ilike(like), Invoice.supplier_name.ilike(like), Invoice.customer_name.ilike(like)))
    if status:
        stmt = stmt.where(Document.status == status)
    if needs_review is not None:
        stmt = stmt.where((Document.status == "needs_review") if needs_review else (Document.status != "needs_review"))
    if file_type:
        stmt = stmt.where(Document.file_type == file_type)
    if supplier:
        stmt = stmt.where(Invoice.supplier_name.ilike(f"%{supplier}%"))
    if date_from:
        stmt = stmt.where(Invoice.invoice_date >= date_from)
    if date_to:
        stmt = stmt.where(Invoice.invoice_date <= date_to)
    if min_total is not None:
        stmt = stmt.where(Invoice.total >= min_total)
    if max_total is not None:
        stmt = stmt.where(Invoice.total <= max_total)
    return stmt


@api.get("/documents")
def list_documents(
    q: str | None = None, status: str | None = None, supplier: str | None = None, file_type: str | None = None,
    date_from: str | None = None, date_to: str | None = None, min_total: float | None = None, max_total: float | None = None,
    needs_review: bool | None = None, limit: int = Query(50, le=2000), offset: int = 0, db: Session = Depends(get_db),
):
    """Keyword search + filters."""
    stmt = _filtered(q, status, supplier, file_type, date_from, date_to, min_total, max_total, needs_review)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    page = stmt.options(selectinload(Document.invoice), selectinload(Document.issues)).order_by(Document.created_at.desc(), Document.part)
    rows = db.scalars(page.limit(limit).offset(offset)).all()
    return {"total": total, "items": [doc_summary(d) for d in rows]}


@api.get("/export")
def export_documents(
    format: str = Query("csv", pattern="^(csv|xlsx)$"),
    q: str | None = None, status: str | None = None, supplier: str | None = None, file_type: str | None = None,
    date_from: str | None = None, date_to: str | None = None, min_total: float | None = None, max_total: float | None = None,
    needs_review: bool | None = None, db: Session = Depends(get_db),
):
    """Download the filtered invoices (one row per document) as CSV or Excel."""
    stmt = _filtered(q, status, supplier, file_type, date_from, date_to, min_total, max_total, needs_review)
    docs = db.scalars(stmt.options(selectinload(Document.invoice), selectinload(Document.issues)).order_by(Document.created_at.desc(), Document.part)).all()
    body, media, ext = exports.build(docs, format)
    return Response(body, media_type=media, headers={"Content-Disposition": f'attachment; filename="invoices.{ext}"'})


@api.get("/documents/{doc_id}")
def get_document(doc_id: str, db: Session = Depends(get_db)):
    return doc_detail(_get(db, doc_id))


@api.get("/documents/{doc_id}/file")
def get_file(doc_id: str, db: Session = Depends(get_db)):
    """The originally uploaded file (inline, so browsers can preview PDFs and images)."""
    d = _get(db, doc_id)
    path = Path(d.stored_path)
    if not path.exists():
        raise HTTPException(404, "Stored file is missing")
    return FileResponse(path, filename=d.filename, content_disposition_type="inline")


@api.get("/documents/{doc_id}/status")
def get_status(doc_id: str, db: Session = Depends(get_db)):
    d = _get(db, doc_id)
    return {"id": d.id, "status": d.status, "error": d.error, "attempts": d.attempts, "processing_ms": d.processing_ms, "history": [{"stage": e.stage, "message": e.message, "at": e.created_at} for e in d.events]}


@api.get("/stats")
def stats(db: Session = Depends(get_db)):
    rows = dict(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    return {"by_status": rows, "total": sum(rows.values())}


class Correction(BaseModel):
    fields: dict


@api.patch("/documents/{doc_id}/extraction")
def correct(doc_id: str, body: Correction, db: Session = Depends(get_db)):
    d = _get(db, doc_id)
    if d.invoice is None:
        raise HTTPException(409, "Document has no extraction yet")
    unknown = set(body.fields) - set(extraction.FIELDS)
    if unknown:
        raise HTTPException(422, f"Unknown field(s): {sorted(unknown)}")
    data = {**d.invoice.data, **body.fields}
    data = extraction.normalize({**data, "uncertain_fields": [f for f in d.invoice.uncertain_fields if f not in body.fields]})
    pipeline.save_invoice(db, d, data, d.invoice.source, corrected=True)
    pipeline.run_validation(db, d)
    pipeline._event(db, d.id, "manual_correction", ", ".join(sorted(body.fields)))
    return doc_detail(d)


@api.post("/documents/{doc_id}/reprocess", status_code=202)
def reprocess(doc_id: str, db: Session = Depends(get_db)):
    d = _get(db, doc_id)
    if d.status in ("queued", "processing"):
        raise HTTPException(409, "Already in progress")
    d.status = "queued"
    db.commit()
    pipeline.enqueue(d.id)
    return {"id": d.id, "status": "queued"}


@api.post("/documents/reprocess-failed", status_code=202)
def reprocess_failed(db: Session = Depends(get_db)):
    ids = db.scalars(select(Document.id).where(Document.status == "failed")).all()
    for i in ids:
        db.get(Document, i).status = "queued"
    db.commit()
    for i in ids:
        pipeline.enqueue(i)
    return {"requeued": len(ids)}


@api.delete("/documents")
def delete_all_documents(confirm: bool = Query(False), db: Session = Depends(get_db)):
    """Irreversibly remove every document, its stored file and its search entry."""
    if not confirm:
        raise HTTPException(400, "Pass confirm=true to delete every document")
    docs = db.scalars(select(Document)).all()
    for d in docs:
        Path(d.stored_path).unlink(missing_ok=True)
        db.delete(d)  # ORM delete so issues, events and the invoice are removed too
    search.remove_documents([d.id for d in docs])
    db.commit()
    return {"deleted": len(docs)}


@api.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, db: Session = Depends(get_db)):
    d = _get(db, doc_id)
    # Invoices split from one file share it: remove the file only with the last of them.
    if not db.scalar(select(func.count()).where(Document.stored_path == d.stored_path, Document.id != d.id)):
        Path(d.stored_path).unlink(missing_ok=True)
    search.remove_document(d.id)
    db.delete(d)
    db.commit()


@api.get("/search")
def search_documents(q: str = Query(min_length=1), mode: str = Query("semantic", pattern="^(semantic|keyword)$"), limit: int = Query(10, le=50), db: Session = Depends(get_db)):
    note = None
    if mode == "semantic":
        try:
            hits = search.semantic_search(q, limit)
            docs = {d.id: d for d in db.scalars(select(Document).where(Document.id.in_([h[0] for h in hits])))}
            return {"mode": "semantic", "items": [{**doc_summary(docs[i]), "score": round(s, 4)} for i, s in hits if i in docs], "note": None}
        except search.SearchUnavailable as e:
            note = f"Semantic search unavailable ({e}); showing keyword results"
    r = list_documents(q=q, limit=limit, db=db)
    return {"mode": "keyword", "items": r["items"], "note": note}


class CrossVerify(BaseModel):
    document_ids: list[str]


@api.post("/cross-verify")
def cross_verify(body: CrossVerify, db: Session = Depends(get_db)):
    """Compare extracted invoices of two or more documents (PDF<->PDF, PDF<->Excel)."""
    if len(body.document_ids) < 2:
        raise HTTPException(422, "Provide at least two document ids")
    docs = [_get(db, i) for i in body.document_ids]
    if any(d.invoice is None for d in docs):
        raise HTTPException(409, "All documents must be processed first")
    matched, mismatches = crossverify.compare([(d.id, d.invoice.data) for d in docs])
    return {"base": docs[0].id, "consistent": not mismatches, "matched_fields": matched, "mismatches": mismatches}


_FILE_KEY = func.coalesce(Document.batch_id, Document.id)


@api.get("/files")
def list_files(db: Session = Depends(get_db)):
    """Uploaded files with the number of invoices found in each."""
    stmt = select(_FILE_KEY, func.min(Document.filename), func.count(), func.max(Document.created_at)).group_by(_FILE_KEY).order_by(func.max(Document.created_at).desc())
    return {"items": [{"id": i, "filename": name, "invoices": n} for i, name, n, _ in db.execute(stmt)]}


class CrossVerifyFiles(BaseModel):
    left: str
    right: str


@api.post("/cross-verify/files")
def cross_verify_files(body: CrossVerifyFiles, db: Session = Depends(get_db)):
    """Compare every invoice of one file with the same invoice number in another."""
    if body.left == body.right:
        raise HTTPException(422, "Choose two different files")

    def invoices(file_id: str):
        docs = db.scalars(select(Document).where(_FILE_KEY == file_id).options(selectinload(Document.invoice)).order_by(Document.part)).all()
        if not docs:
            raise HTTPException(404, "File not found")
        if any(d.status in ("queued", "processing") for d in docs):
            raise HTTPException(409, "The file is still being processed")
        if not any(d.invoice for d in docs):
            raise HTTPException(409, f"No invoice was extracted from {docs[0].filename}")
        return [(d.id, d.invoice.data) for d in docs if d.invoice]

    return crossverify.compare_files(invoices(body.left), invoices(body.right))


app.include_router(auth.router)
app.include_router(api)
