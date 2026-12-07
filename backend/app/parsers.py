"""Document parsing: digital PDF, scanned PDF/images (OCR), spreadsheets, CSV."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from PIL import Image, ImageSequence

from . import ocr

Image.MAX_IMAGE_PIXELS = 120_000_000  # decompression-bomb guard

ALLOWED_EXT = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}
OCR_MIN_CONF = 0.6
PDF_TEXT_MIN_CHARS = 20


class ParseError(Exception):
    """File is corrupted, unsupported or unreadable."""


@dataclass
class Parsed:
    text: str
    pages: int
    kind: str
    ocr_used: bool = False
    warnings: list[str] = field(default_factory=list)
    page_texts: list[str] = field(default_factory=list)          # PDF / TIFF: text of each page
    tables: list[tuple[str, list[list[str]]]] = field(default_factory=list)  # spreadsheets: (sheet, rows)


def detect_type(path: Path, filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXT:
        raise ParseError(f"Unsupported file extension '{ext}'")
    head = path.read_bytes()[:16] if path.exists() else b""
    if not head:
        raise ParseError("File is empty")
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"\x89PNG"):
        return "image"
    if head.startswith(b"\xff\xd8\xff"):
        return "image"
    if head[:4] in (b"II*\x00", b"MM\x00*"):
        return "image"
    if head.startswith(b"PK\x03\x04"):
        return "xlsx"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return "xls"
    if ext == ".csv" and b"\x00" not in path.read_bytes()[:4096]:
        return "csv"
    raise ParseError(f"File content does not match extension '{ext}' (corrupted or renamed file)")


def parse(path: Path, filename: str, on_page=None) -> Parsed:
    """`on_page(done, total)` is called as pages of a long document are read."""
    kind = detect_type(path, filename)
    try:
        if kind == "pdf":
            return parse_pdf(path, kind, on_page)
        return {"image": parse_image, "xlsx": parse_sheet, "xls": parse_sheet, "csv": parse_csv}[kind](path, kind)
    except ParseError:
        raise
    except Exception as e:  # any library failure on a broken file
        raise ParseError(f"Could not read {kind} file: {type(e).__name__}: {e}") from e


_BENGALI = re.compile("[ঀ-৿]")
_REPEATED_SIGN = re.compile("([া-ৌ])\\1+")


def page_text(page) -> str:
    """Page text with one line per *visual* row.

    PyMuPDF's plain text puts every table cell on its own line ("Total" / "170.50"), which separates a label
    from its value. Rebuilding rows from word positions keeps "Total  170.50" together; a wide gap becomes two
    spaces so columns stay recognisable.
    """
    words = sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    rows: list[list] = []
    for w in words:
        mid, height = (w[1] + w[3]) / 2, w[3] - w[1]
        if rows and abs(mid - rows[-1][0]) <= max(rows[-1][1], height) * 0.5:
            rows[-1][2].append(w)
        else:
            rows.append([mid, height, [w]])
    lines = []
    for _, _, row in rows:
        row.sort(key=lambda w: w[0])
        line = row[0][4]
        for prev, w in zip(row, row[1:]):
            gap, h = w[0] - prev[2], max(prev[3] - prev[1], 4)
            if gap > 1.5 * h:  # normal word space is ~0.2h, table columns are several h apart
                line += "  " + w[4]
            elif gap > 0.5 * h and _BENGALI.match(prev[4][-1]) and _BENGALI.match(w[4][0]):
                line += w[4]  # some Bangla PDFs split one word into glyph pieces with a small seam
            else:
                line += " " + w[4]
        lines.append(line)
    # Those same PDFs often repeat a vowel sign (ক্রেতাা); a sign can never legitimately repeat in Bengali.
    return _REPEATED_SIGN.sub(r"\1", "\n".join(lines)).strip()


def parse_pdf(path: Path, kind: str = "pdf", on_page=None) -> Parsed:
    import pymupdf as fitz

    try:
        doc = fitz.open(path)
    except Exception as e:
        raise ParseError(f"Corrupted PDF: {e}") from e
    with doc:
        if doc.needs_pass:
            raise ParseError("PDF is password-protected")
        n = doc.page_count
        if n == 0:
            raise ParseError("PDF has no pages")
        parts, warnings, used_ocr, failed = [], [], False, 0
        for i in range(n):
            try:
                page = doc.load_page(i)
                text = page_text(page)
                if len(text) < PDF_TEXT_MIN_CHARS:  # scanned page -> OCR
                    pix = page.get_pixmap(dpi=200)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
                    text, conf = ocr.ocr_image(img)
                    used_ocr = True
                    if text and conf < OCR_MIN_CONF:
                        warnings.append(f"page {i + 1}: low OCR confidence ({conf:.2f})")
                parts.append(text)
            except Exception as e:
                failed += 1
                parts.append("")
                warnings.append(f"page {i + 1} unreadable: {e}")
            if on_page:
                on_page(i + 1, n)
        if failed == n:
            raise ParseError("No page of the PDF could be read")
    return Parsed(_join_pages(parts), n, kind, used_ocr, warnings, page_texts=parts)


def _join_pages(pages: list[str]) -> str:
    return "\n\n".join(f"--- page {i} ---\n{t}" for i, t in enumerate(pages, 1)) if any(p.strip() for p in pages) else ""


def parse_image(path: Path, kind: str = "image") -> Parsed:
    try:
        img = Image.open(path)
        img.load()
    except Exception as e:
        raise ParseError(f"Corrupted image: {e}") from e
    frames = [f.copy() for f in ImageSequence.Iterator(img)]  # multi-page TIFF
    parts, warnings = [], []
    for i, fr in enumerate(frames):
        text, conf = ocr.ocr_image(fr)
        if not text.strip():
            warnings.append(f"page {i + 1}: no text recognised")
        elif conf < OCR_MIN_CONF:
            warnings.append(f"page {i + 1}: low OCR confidence ({conf:.2f})")
        parts.append(text)
    if not any(p.strip() for p in parts):
        raise ParseError("OCR found no text in the image")
    return Parsed(_join_pages(parts), len(frames), kind, True, warnings, page_texts=parts)


def _df_rows(df: pd.DataFrame) -> list[list[str]]:
    df = df.dropna(how="all").dropna(axis=1, how="all")
    rows = [["" if pd.isna(c) else str(c).strip() for c in row] for row in df.itertuples(index=False)]
    return [r for r in rows if any(r)]


def parse_sheet(path: Path, kind: str) -> Parsed:
    try:
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=object)
    except Exception as e:
        raise ParseError(f"Corrupted or unreadable spreadsheet: {e}") from e
    parts, warnings, tables = [], [], []
    for name, df in sheets.items():
        rows = _df_rows(df)
        t = "\n".join(" | ".join(r) for r in rows)
        if not t:
            warnings.append(f"sheet '{name}' is empty")
            continue
        parts.append(f"=== Sheet: {name} ===\n{t}")
        tables.append((str(name), rows))
    if not parts:
        raise ParseError("Spreadsheet contains no data")
    return Parsed("\n\n".join(parts), len(sheets), kind, False, warnings, tables=tables)


def _decode_csv(raw: bytes) -> tuple[str, list[str]]:
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return raw.decode(enc), ([] if enc == "utf-8-sig" else [f"decoded as {enc}"])
        except UnicodeDecodeError:
            continue
    raise ParseError("CSV encoding not recognised")


def parse_csv(path: Path, kind: str = "csv") -> Parsed:
    text, warnings = _decode_csv(path.read_bytes())
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel  # single-column or unsniffable: plain commas
    # csv.reader keeps rows of different lengths (invoices are not rectangular), so nothing is dropped.
    rows = [[c.strip() for c in row] for row in csv.reader(io.StringIO(text), dialect)]
    lines = [" | ".join(c for c in row if c) for row in rows if any(row)]
    if not lines:
        raise ParseError("CSV is empty or contains no data")
    return Parsed("\n".join(lines), 1, kind, False, warnings, tables=[("", [r for r in rows if any(r)])])
