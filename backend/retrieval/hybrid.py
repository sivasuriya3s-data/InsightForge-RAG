"""Hybrid (dense + sparse) retrieval with Reciprocal Rank Fusion done inside Qdrant."""

from qdrant_client import QdrantClient, models

from backend.ingestion.embedder import Embedder
from backend.retrieval.models import RetrievedChunk
from backend.retrieval.qdrant_store import DENSE, SPARSE


class HybridRetriever:
    def __init__(
        self,
        client: QdrantClient,
        collection: str,
        embedder: Embedder,
        prefetch_limit: int = 30,
    ):
        self.client = client
        self.collection = collection
        self.embedder = embedder
        self.prefetch_limit = prefetch_limit

    def search(self, query: str, limit: int = 20) -> list[RetrievedChunk]:
        if not self.client.collection_exists(self.collection):
            return []
        (dense, sparse), = self.embedder.embed([query])
        res = self.client.query_points(
            collection_name=self.collection,
            prefetch=[
                models.Prefetch(query=dense, using=DENSE, limit=self.prefetch_limit),
                models.Prefetch(
                    query=models.SparseVector(indices=sparse.indices, values=sparse.values),
                    using=SPARSE,
                    limit=self.prefetch_limit,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [_to_chunk(p) for p in res.points]


def _to_chunk(p: models.ScoredPoint) -> RetrievedChunk:
    pl = p.payload or {}
    return RetrievedChunk(
        text=pl.get("text", ""),
        doc_id=pl.get("doc_id", ""),
        filename=pl.get("filename", ""),
        chunk_index=pl.get("chunk_index", 0),
        page_start=pl.get("page_start"),
        page_end=pl.get("page_end"),
        section=pl.get("section"),
        score=float(p.score),
        kind=pl.get("kind", "text"),
    )
