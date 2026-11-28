from pathlib import Path

import httpx
from qdrant_client import QdrantClient

from backend.app.deps import get_llm, get_retriever
from backend.app.main import app
from backend.ingestion.pipeline import IngestionPipeline
from backend.retrieval.hybrid import HybridRetriever
from backend.retrieval.models import RetrievedChunk
from backend.retrieval.qdrant_store import QdrantStore
from backend.retrieval.reranker import NoopReranker
from evals.baseline_naive_rag import naive_rag
from tests.conftest import DIM
from tests.fakes import ScriptedLLM


def build(embedder, repo, csv: Path):
    client = QdrantClient(":memory:")
    store = QdrantStore(client, "docs", DIM)
    IngestionPipeline(embedder, store, repo, max_tokens=60, overlap_tokens=10).ingest_file(csv)
    return HybridRetriever(client, "docs", embedder)


def test_hybrid_search_returns_metadata(sample_csv, embedder, repo) -> None:
    r = build(embedder, repo, sample_csv)
    hits = r.search("region r7 quarter", limit=3)
    assert 0 < len(hits) <= 3
    assert all(isinstance(h, RetrievedChunk) and h.filename == "sales.csv" for h in hits)
    assert all(h.text for h in hits)


def test_hybrid_search_missing_collection_is_empty(embedder) -> None:
    r = HybridRetriever(QdrantClient(":memory:"), "nope", embedder)
    assert r.search("anything") == []


def test_exact_text_ranks_first(sample_csv, embedder, repo) -> None:
    r = build(embedder, repo, sample_csv)
    first = r.search("x", limit=1)[0]
    again = r.search(first.text, limit=3)
    assert again[0].key == first.key  # identical text -> identical dense AND sparse vector


def test_noop_reranker_truncates() -> None:
    chunks = [RetrievedChunk("t", "d", "f", i) for i in range(5)]
    assert NoopReranker().rerank("q", chunks, 2) == chunks[:2]


def test_naive_rag_single_retrieve_generate(sample_csv, embedder, repo) -> None:
    r = build(embedder, repo, sample_csv)
    llm = ScriptedLLM({"numbered context": "answer-42"})
    res = naive_rag("what is r7?", r, llm, k=3)
    assert res.answer == "answer-42"
    assert len(llm.calls) == 1
    assert "[1]" in llm.calls[0][1]
    assert 0 < len(res.contexts) <= 3


async def test_query_naive_endpoint(sample_csv, embedder, repo) -> None:
    r = build(embedder, repo, sample_csv)
    app.dependency_overrides[get_retriever] = lambda: r
    app.dependency_overrides[get_llm] = lambda: ScriptedLLM({"numbered context": "hi"})
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://t"
        ) as c:
            resp = await c.post("/query/naive", json={"question": "region?"})
    finally:
        app.dependency_overrides.clear()
    assert resp.status_code == 200
    body = resp.json()
    assert body["answer"] == "hi" and body["sources"]
