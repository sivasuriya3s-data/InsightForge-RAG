from pathlib import Path

import httpx
import pytest
from qdrant_client import QdrantClient

from backend.app.api.ingest import get_pipeline
from backend.app.main import app
from backend.ingestion.parser import UnsupportedFileType, parse_document
from backend.ingestion.pipeline import IngestionPipeline
from backend.retrieval.qdrant_store import DENSE, SPARSE, QdrantStore
from tests.conftest import DIM


def make_pipeline(embedder, repo) -> tuple[IngestionPipeline, QdrantClient]:
    client = QdrantClient(":memory:")
    store = QdrantStore(client, "docs", DIM)
    return IngestionPipeline(embedder, store, repo, max_tokens=120, overlap_tokens=20), client


def test_parse_csv_into_table_elements(sample_csv: Path) -> None:
    doc = parse_document(sample_csv)
    assert doc.filename == "sales.csv"
    assert len(doc.elements) == 3  # 45 rows / 20 per element
    assert all(e.kind == "table" for e in doc.elements)
    assert doc.elements[0].text.startswith("| region | quarter | revenue |")


def test_parse_rejects_unknown_extension(tmp_path: Path) -> None:
    p = tmp_path / "x.exe"
    p.write_text("x")
    with pytest.raises(UnsupportedFileType):
        parse_document(p)


def test_pipeline_ingests_csv_into_qdrant(sample_csv, embedder, repo) -> None:
    pipeline, client = make_pipeline(embedder, repo)
    result = pipeline.ingest_file(sample_csv)
    assert result.n_chunks >= 3
    assert repo.rows == [(result.doc_id, "sales.csv", result.n_chunks)]

    info = client.get_collection("docs")
    assert info.points_count == result.n_chunks
    assert DENSE in info.config.params.vectors
    assert SPARSE in info.config.params.sparse_vectors

    points, _ = client.scroll("docs", limit=100, with_payload=True, with_vectors=True)
    p = points[0]
    assert p.payload["doc_id"] == result.doc_id
    assert p.payload["filename"] == "sales.csv"
    assert {"chunk_index", "page_start", "page_end", "section", "text"} <= p.payload.keys()
    assert len(p.vector[DENSE]) == DIM
    assert len(p.vector[SPARSE].indices) > 0


def test_identical_reupload_is_skipped(sample_csv, embedder, repo) -> None:
    pipeline, client = make_pipeline(embedder, repo)
    a = pipeline.ingest_file(sample_csv)
    b = pipeline.ingest_file(sample_csv)
    assert not a.duplicate and b.duplicate
    assert b.doc_id == a.doc_id and b.n_chunks == a.n_chunks
    assert client.get_collection("docs").points_count == a.n_chunks  # nothing re-indexed
    assert len(repo.rows) == 1


def test_changed_file_is_indexed_as_a_new_document(sample_csv, embedder, repo) -> None:
    pipeline, client = make_pipeline(embedder, repo)
    a = pipeline.ingest_file(sample_csv)
    extra = sample_csv.read_text(encoding="utf-8") + "\nr99,Q1,1"
    sample_csv.write_text(extra, encoding="utf-8")
    b = pipeline.ingest_file(sample_csv)
    assert not b.duplicate and b.doc_id != a.doc_id
    assert client.get_collection("docs").points_count == a.n_chunks + b.n_chunks


@pytest.fixture
async def api_client(embedder, repo):
    pipeline, _ = make_pipeline(embedder, repo)
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_post_ingest_csv(api_client, sample_csv) -> None:
    with sample_csv.open("rb") as fh:
        resp = await api_client.post("/ingest", files={"file": ("sales.csv", fh, "text/csv")})
    assert resp.status_code == 200
    body = resp.json()
    assert body["filename"] == "sales.csv"
    assert body["n_chunks"] >= 3


async def test_post_ingest_rejects_unsupported(api_client) -> None:
    resp = await api_client.post("/ingest", files={"file": ("evil.exe", b"MZ", "application/x")})
    assert resp.status_code == 415


async def test_post_ingest_strips_path_from_filename(api_client, sample_csv) -> None:
    with sample_csv.open("rb") as fh:
        resp = await api_client.post(
            "/ingest", files={"file": ("../../etc/sales.csv", fh, "text/csv")}
        )
    assert resp.status_code == 200
    assert resp.json()["filename"] == "sales.csv"


def test_pdf_with_docling(sample_pdf, embedder, repo) -> None:
    """Integration: needs `uv sync --group ingestion` and downloads Docling models."""
    pytest.importorskip("docling")
    pipeline, client = make_pipeline(embedder, repo)
    result = pipeline.ingest_file(sample_pdf)
    assert result.n_chunks >= 1
    points, _ = client.scroll("docs", limit=10, with_payload=True)
    assert any("Revenue" in p.payload["text"] for p in points)
    assert points[0].payload["page_start"] == 1


# ---- BGE-M3 post-processing (pure; the model itself is exercised in the container) ----
def test_lexical_weights_max_pools_and_skips_special_tokens() -> None:
    from backend.ingestion.embedder import lexical_weights

    # token 7 appears twice (max wins); 0 and 2 are special; token 9 has zero weight
    sv = lexical_weights([0.5, 0.2, 0.9, 0.4, 0.0, 0.1], [0, 7, 7, 5, 9, 2], skip_ids={0, 2})
    got = dict(zip(sv.indices, sv.values, strict=True))
    assert got == {7: 0.9, 5: 0.4}
    assert all(isinstance(i, int) for i in sv.indices)


def test_lexical_weights_empty() -> None:
    from backend.ingestion.embedder import lexical_weights

    sv = lexical_weights([], [], set())
    assert sv.indices == [] and sv.values == []
