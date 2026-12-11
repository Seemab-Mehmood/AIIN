"""Offline document parsers for PDF, DOCX, TXT/MD, and CSV with page tracking."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from docx import Document as DocxDocument
from pypdf import PdfReader


@dataclass
class PageContent:
    page_number: int
    text: str


@dataclass
class ParsedDocument:
    filename: str
    file_type: str
    page_count: int
    pages: List[PageContent] = field(default_factory=list)
    full_text: str = ""
    summary_preview: str = ""


def _clean_text(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _paginate_blocks(blocks: list[str], target_chars: int = 2200) -> list[PageContent]:
    pages: list[PageContent] = []
    current: list[str] = []
    current_len = 0

    for block in blocks:
        cleaned = block.strip()
        if not cleaned:
            continue
        if current and current_len + len(cleaned) > target_chars:
            pages.append(PageContent(page_number=len(pages) + 1, text="\n\n".join(current)))
            current = [cleaned]
            current_len = len(cleaned)
        else:
            current.append(cleaned)
            current_len += len(cleaned) + 2

    if current:
        pages.append(PageContent(page_number=len(pages) + 1, text="\n\n".join(current)))

    if not pages:
        pages.append(PageContent(page_number=1, text=""))
    return pages


def parse_pdf(raw_bytes: bytes, filename: str) -> ParsedDocument:
    reader = PdfReader(io.BytesIO(raw_bytes))
    pages: list[PageContent] = []
    for idx, page in enumerate(reader.pages, start=1):
        extracted = _clean_text(page.extract_text() or "")
        pages.append(PageContent(page_number=idx, text=extracted))

    if not pages:
        pages.append(PageContent(page_number=1, text=""))

    full_text = "\n\n".join(
        f"--- Page {p.page_number} ---\n{p.text}" for p in pages if p.text
    ).strip()
    preview = _make_preview(full_text)
    return ParsedDocument(
        filename=filename,
        file_type="PDF",
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        summary_preview=preview,
    )


def parse_docx(raw_bytes: bytes, filename: str) -> ParsedDocument:
    doc = DocxDocument(io.BytesIO(raw_bytes))
    blocks: list[str] = []

    for para in doc.paragraphs:
        txt = _clean_text(para.text)
        if txt:
            style_name = (para.style.name or "").lower() if para.style else ""
            if "heading" in style_name:
                blocks.append(f"## {txt}")
            else:
                blocks.append(txt)

    for table in doc.tables:
        rows_txt = []
        for row in table.rows:
            cells = [_clean_text(cell.text) for cell in row.cells]
            if any(cells):
                rows_txt.append(" | ".join(cells))
        if rows_txt:
            blocks.append("\n".join(rows_txt))

    pages = _paginate_blocks(blocks, target_chars=2200)
    full_text = "\n\n".join(p.text for p in pages if p.text).strip()
    return ParsedDocument(
        filename=filename,
        file_type="DOCX",
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        summary_preview=_make_preview(full_text),
    )


def parse_txt(raw_bytes: bytes, filename: str) -> ParsedDocument:
    try:
        decoded = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    if "\x0c" in decoded:
        raw_pages = decoded.split("\x0c")
        pages = [
            PageContent(page_number=idx, text=_clean_text(p))
            for idx, p in enumerate(raw_pages, start=1)
            if _clean_text(p)
        ]
    else:
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", decoded) if p.strip()]
        pages = _paginate_blocks(paragraphs, target_chars=2200)

    if not pages:
        pages = [PageContent(page_number=1, text=_clean_text(decoded))]

    full_text = "\n\n".join(p.text for p in pages if p.text).strip()
    ext = Path(filename).suffix.upper().lstrip(".") or "TXT"
    return ParsedDocument(
        filename=filename,
        file_type=ext,
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        summary_preview=_make_preview(full_text),
    )


def parse_csv(raw_bytes: bytes, filename: str) -> ParsedDocument:
    try:
        decoded = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        decoded = raw_bytes.decode("latin-1", errors="replace")

    reader = csv.reader(io.StringIO(decoded))
    rows = [r for r in reader if any(cell.strip() for cell in r)]
    if not rows:
        return ParsedDocument(
            filename=filename,
            file_type="CSV",
            page_count=1,
            pages=[PageContent(page_number=1, text="")],
            full_text="",
            summary_preview="Empty CSV dataset.",
        )

    headers = [h.strip() or f"Column_{i+1}" for i, h in enumerate(rows[0])]
    data_rows = rows[1:] if len(rows) > 1 else []

    rows_per_page = 20
    pages: list[PageContent] = []
    if not data_rows:
        pages.append(PageContent(page_number=1, text="Columns: " + ", ".join(headers)))
    else:
        for start in range(0, len(data_rows), rows_per_page):
            chunk_rows = data_rows[start : start + rows_per_page]
            lines = [f"Dataset: {filename} | Columns: {', '.join(headers)}"]
            for offset, row in enumerate(chunk_rows, start=start + 1):
                pairs = []
                for idx, header in enumerate(headers):
                    val = row[idx].strip() if idx < len(row) else ""
                    if val:
                        pairs.append(f"{header}: {val}")
                lines.append(f"Row {offset}: " + "; ".join(pairs))
            pages.append(PageContent(page_number=len(pages) + 1, text="\n".join(lines)))

    full_text = "\n\n".join(p.text for p in pages).strip()
    preview = f"Structured CSV with {len(data_rows)} records across columns: {', '.join(headers[:8])}."
    return ParsedDocument(
        filename=filename,
        file_type="CSV",
        page_count=len(pages),
        pages=pages,
        full_text=full_text,
        summary_preview=preview,
    )


def _make_preview(text: str, max_len: int = 240) -> str:
    single = re.sub(r"\s+", " ", text).strip()
    if len(single) <= max_len:
        return single
    return single[: max_len - 3].rsplit(" ", 1)[0] + "..."


def parse_document_bytes(filename: str, raw_bytes: bytes) -> ParsedDocument:
    """Dispatch document parsing based on file extension."""
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":
        return parse_pdf(raw_bytes, filename)
    if ext == ".docx":
        return parse_docx(raw_bytes, filename)
    if ext == ".csv":
        return parse_csv(raw_bytes, filename)
    if ext in {".txt", ".md"}:
        return parse_txt(raw_bytes, filename)
    raise ValueError(
        f"Unsupported file format '{ext}'. Supported types: PDF, DOCX, TXT, MD, CSV."
    )
