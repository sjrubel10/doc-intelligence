"""Semantic search via ChromaDB (local embeddings, no API key needed)."""
from __future__ import annotations

import logging
import threading

from .config import settings

log = logging.getLogger(__name__)
_col = None
_lock = threading.Lock()


class SearchUnavailable(Exception):
    pass


def _collection():
    global _col
    with _lock:
        if _col is None:
            try:
                import chromadb

                client = chromadb.PersistentClient(path=str(settings.data_dir / "chroma"))
                _col = client.get_or_create_collection("documents", metadata={"hnsw:space": "cosine"})
            except Exception as e:
                raise SearchUnavailable(str(e)) from e
    return _col


def index_document(doc_id: str, text: str, meta: dict) -> bool:
    try:
        col = _collection()
        clean = {k: v for k, v in meta.items() if v is not None}
        col.upsert(ids=[doc_id], documents=[text[:8000] or " "], metadatas=[clean or {"_": "1"}])
        return True
    except Exception as e:
        log.warning("semantic indexing failed for %s: %s", doc_id, e)
        return False


def remove_documents(doc_ids: list[str]):
    if not doc_ids:
        return
    try:
        _collection().delete(ids=doc_ids)
    except Exception:  # the search index is optional; never block a delete because of it
        pass


def remove_document(doc_id: str):
    remove_documents([doc_id])


def semantic_search(query: str, limit: int = 10) -> list[tuple[str, float]]:
    try:
        col = _collection()
        if col.count() == 0:
            return []
        r = col.query(query_texts=[query], n_results=min(limit, col.count()))
    except SearchUnavailable:
        raise
    except Exception as e:
        raise SearchUnavailable(str(e)) from e
    return [(i, 1 - d) for i, d in zip(r["ids"][0], r["distances"][0])]
