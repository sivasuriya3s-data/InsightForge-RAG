from dataclasses import dataclass
from typing import Protocol

import psycopg


@dataclass(frozen=True)
class ExistingDocument:
    doc_id: str
    filename: str
    n_chunks: int


class DocumentRepository(Protocol):
    def add(
        self,
        doc_id: str,
        filename: str,
        n_chunks: int,
        table_name: str | None = None,
        content_hash: str | None = None,
    ) -> None: ...

    def find_by_hash(self, content_hash: str) -> ExistingDocument | None: ...


class PostgresDocumentRepository:
    """Stores document metadata. Chunk text/vectors live in Qdrant."""

    def __init__(self, dsn: str):
        self.dsn = dsn

    def _ensure_table(self, conn: psycopg.Connection) -> None:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS documents (
                id UUID PRIMARY KEY,
                filename TEXT NOT NULL,
                n_chunks INTEGER NOT NULL,
                table_name TEXT,
                content_hash TEXT,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS table_name TEXT")
        conn.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS content_hash TEXT")
        conn.execute("CREATE INDEX IF NOT EXISTS documents_hash_idx ON documents (content_hash)")

    def add(
        self,
        doc_id: str,
        filename: str,
        n_chunks: int,
        table_name: str | None = None,
        content_hash: str | None = None,
    ) -> None:
        with psycopg.connect(self.dsn) as conn:
            self._ensure_table(conn)
            conn.execute(
                "INSERT INTO documents (id, filename, n_chunks, table_name, content_hash) "
                "VALUES (%s, %s, %s, %s, %s)",
                (doc_id, filename, n_chunks, table_name, content_hash),
            )

    def find_by_hash(self, content_hash: str) -> ExistingDocument | None:
        with psycopg.connect(self.dsn) as conn:
            self._ensure_table(conn)
            row = conn.execute(
                "SELECT id::text, filename, n_chunks FROM documents "
                "WHERE content_hash = %s ORDER BY created_at LIMIT 1",
                (content_hash,),
            ).fetchone()
        return ExistingDocument(*row) if row else None
