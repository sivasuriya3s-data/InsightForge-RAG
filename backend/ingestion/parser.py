"""Parse PDF/DOCX (via Docling) and CSV (stdlib) into location-aware elements."""

import csv
from pathlib import Path

from backend.ingestion.models import Element, ParsedDocument

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".csv"}
CSV_ROWS_PER_ELEMENT = 20


class UnsupportedFileType(ValueError):
    pass


def parse_document(path: Path, filename: str | None = None) -> ParsedDocument:
    name = filename or path.name
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise UnsupportedFileType(f"Unsupported file type: {ext or '(none)'}")
    if ext == ".csv":
        return ParsedDocument(name, _parse_csv(path))
    return ParsedDocument(name, _parse_docling(path))


def _md_row(cells: list[str]) -> str:
    return "| " + " | ".join(c.replace("|", "\\|").strip() for c in cells) + " |"


def _parse_csv(path: Path) -> list[Element]:
    with path.open(newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    sep = "| " + " | ".join("---" for _ in header) + " |"
    elements: list[Element] = []
    for i in range(0, max(len(body), 1), CSV_ROWS_PER_ELEMENT):
        batch = body[i : i + CSV_ROWS_PER_ELEMENT]
        lines = [_md_row(header), sep, *(_md_row(r) for r in batch)]
        elements.append(
            Element(
                text="\n".join(lines),
                page=None,
                section=f"rows {i + 1}-{i + len(batch)}",
                kind="table",
            )
        )
    return elements


def _parse_docling(path: Path) -> list[Element]:
    # Imported lazily: docling is a heavy optional dependency group ("ingestion").
    from docling.document_converter import DocumentConverter
    from docling_core.types.doc import SectionHeaderItem, TableItem, TextItem

    doc = DocumentConverter().convert(str(path)).document
    section: str | None = None
    elements: list[Element] = []
    for item, _level in doc.iterate_items():
        prov = getattr(item, "prov", None)
        page = prov[0].page_no if prov else None
        if isinstance(item, SectionHeaderItem):
            section = item.text
        elif isinstance(item, TableItem):
            text = item.export_to_markdown(doc=doc).strip()
            if text:
                elements.append(Element(text, page, section, "table"))
        elif isinstance(item, TextItem):
            text = item.text.strip()
            if text:
                elements.append(Element(text, page, section, "text"))
    return elements
