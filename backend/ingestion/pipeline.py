import hashlib
import uuid
from pathlib import Path

from backend.guardrails.service import Guardrails
from backend.ingestion.chunker import chunk_elements
from backend.ingestion.csv_loader import TableStore
from backend.ingestion.embedder import Embedder
from backend.ingestion.models import EmbeddedChunk, IngestResult
from backend.ingestion.parser import parse_document
from backend.ingestion.repository import DocumentRepository
from backend.retrieval.qdrant_store import QdrantStore

EMBED_BATCH = 16


class IngestionPipeline:
    def __init__(
        self,
        embedder: Embedder,
        store: QdrantStore,
        repo: DocumentRepository,
        max_tokens: int = 700,
        overlap_tokens: int = 80,
        tables: TableStore | None = None,
        guard: Guardrails | None = None,
    ):
        self.embedder = embedder
        self.store = store
        self.repo = repo
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens
        self.tables = tables
        self.guard = guard

    def ingest_file(self, path: Path, filename: str | None = None) -> IngestResult:
        content_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        existing = self.repo.find_by_hash(content_hash)
        if existing:  # identical bytes already indexed: skip the expensive pipeline
            return IngestResult(
                existing.doc_id, existing.filename, existing.n_chunks, duplicate=True
            )
        parsed = parse_document(path, filename)
        chunks = chunk_elements(parsed.elements, self.max_tokens, self.overlap_tokens)
        dropped = masked = 0
        if self.guard:  # scan for injection + mask PII BEFORE anything is embedded or stored
            report = self.guard.sanitize_chunks(chunks)
            chunks, dropped, masked = report.chunks, report.dropped, report.masked
        items: list[EmbeddedChunk] = []
        for i in range(0, len(chunks), EMBED_BATCH):
            batch = chunks[i : i + EMBED_BATCH]
            vectors = self.embedder.embed([c.text for c in batch])
            items.extend(
                EmbeddedChunk(c, dense, sparse)
                for c, (dense, sparse) in zip(batch, vectors, strict=True)
            )
        doc_id = str(uuid.uuid4())
        self.store.ensure_collection()
        n = self.store.upsert(doc_id, parsed.filename, items)
        table = None
        if self.tables and Path(parsed.filename).suffix.lower() == ".csv":
            table = self.tables.load_csv(path, doc_id, parsed.filename)
        self.repo.add(doc_id, parsed.filename, n, table, content_hash)
        return IngestResult(doc_id, parsed.filename, n, dropped, masked)
