import shutil
import tempfile
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from qdrant_client import QdrantClient

from backend.app.config import get_settings
from backend.app.schemas.ingest import IngestResponse
from backend.ingestion.embedder import BGEM3Embedder
from backend.ingestion.parser import SUPPORTED_EXTENSIONS, UnsupportedFileType
from backend.ingestion.pipeline import IngestionPipeline
from backend.ingestion.repository import PostgresDocumentRepository
from backend.retrieval.qdrant_store import QdrantStore

router = APIRouter()


@lru_cache
def get_pipeline() -> IngestionPipeline:
    s = get_settings()
    return IngestionPipeline(
        embedder=BGEM3Embedder(s.embedding_model, s.embedding_dim),
        store=QdrantStore(QdrantClient(url=s.qdrant_url), s.qdrant_collection, s.embedding_dim),
        repo=PostgresDocumentRepository(s.postgres_dsn),
        max_tokens=s.chunk_max_tokens,
        overlap_tokens=s.chunk_overlap_tokens,
    )


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    file: UploadFile, pipeline: IngestionPipeline = Depends(get_pipeline)
) -> IngestResponse:
    name = Path(file.filename or "").name
    if Path(name).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            415, f"Unsupported file type. Allowed: {sorted(SUPPORTED_EXTENSIONS)}"
        )
    with tempfile.TemporaryDirectory() as tmp:
        dest = Path(tmp) / name
        with dest.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        try:
            result = await run_in_threadpool(pipeline.ingest_file, dest, name)
        except UnsupportedFileType as exc:
            raise HTTPException(415, str(exc)) from exc
    return IngestResponse(doc_id=result.doc_id, filename=result.filename, n_chunks=result.n_chunks)
