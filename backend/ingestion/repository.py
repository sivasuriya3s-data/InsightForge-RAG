from typing import Protocol

import psycopg


class DocumentRepository(Protocol):
    def add(
        self, doc_id: str, filename: str, n_chunks: int, table_name: str | None = None
    ) -> None: ...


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
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        conn.execute("ALTER TABLE documents ADD COLUMN IF NOT EXISTS table_name TEXT")

    def add(
        self, doc_id: str, filename: str, n_chunks: int, table_name: str | None = None
    ) -> None:
        with psycopg.connect(self.dsn) as conn:
            self._ensure_table(conn)
            conn.execute(
                "INSERT INTO documents (id, filename, n_chunks, table_name) "
                "VALUES (%s, %s, %s, %s)",
                (doc_id, filename, n_chunks, table_name),
            )
