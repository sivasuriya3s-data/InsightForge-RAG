import shutil
import tempfile
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from backend.app.cache import SemanticCache
from backend.app.config import get_settings
from backend.app.deps import get_cache, get_embedder, get_guardrails, get_store
from backend.app.schemas.ingest import IngestResponse
from backend.ingestion.csv_loader import PostgresTableStore
from backend.ingestion.parser import SUPPORTED_EXTENSIONS, UnsupportedFileType
from backend.ingestion.pipeline import IngestionPipeline
from backend.ingestion.repository import PostgresDocumentRepository
from backend.observability.metrics import INGEST_CHUNKS

router = APIRouter()


def get_pipeline() -> IngestionPipeline:
    s = get_settings()
    return IngestionPipeline(
        embedder=get_embedder(),
        store=get_store(),
        repo=PostgresDocumentRepository(s.postgres_dsn),
        max_tokens=s.chunk_max_tokens,
        overlap_tokens=s.chunk_overlap_tokens,
        tables=PostgresTableStore(s.postgres_dsn),
        guard=get_guardrails(),
    )


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    file: UploadFile,
    pipeline: IngestionPipeline = Depends(get_pipeline),
    cache: SemanticCache = Depends(get_cache),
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
    INGEST_CHUNKS.inc(result.n_chunks)
    await run_in_threadpool(cache.clear)  # new knowledge invalidates cached answers
    return IngestResponse(**asdict(result))
