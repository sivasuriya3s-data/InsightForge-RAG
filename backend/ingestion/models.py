from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class Element:
    """A parsed piece of a document (paragraph or table) with its location."""

    text: str
    page: int | None = None
    section: str | None = None
    kind: Literal["text", "table"] = "text"


@dataclass
class ParsedDocument:
    filename: str
    elements: list[Element] = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    text: str
    chunk_index: int
    page_start: int | None
    page_end: int | None
    section: str | None
    kind: Literal["text", "table"] = "text"


@dataclass(frozen=True)
class SparseVector:
    indices: list[int]
    values: list[float]


@dataclass(frozen=True)
class EmbeddedChunk:
    chunk: Chunk
    dense: list[float]
    sparse: SparseVector


@dataclass(frozen=True)
class IngestResult:
    doc_id: str
    filename: str
    n_chunks: int
    n_dropped: int = 0  # chunks removed by the injection scanner
    n_pii_masked: int = 0  # chunks in which PII was masked
    duplicate: bool = False  # identical file already indexed; nothing was re-processed
