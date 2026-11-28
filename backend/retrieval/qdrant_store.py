import uuid

from qdrant_client import QdrantClient, models

from backend.ingestion.models import EmbeddedChunk

DENSE = "dense"
SPARSE = "sparse"
_NAMESPACE = uuid.UUID("6f1f3d1e-5c0a-4a53-9f43-2b1a7d6a9e10")


class QdrantStore:
    """Qdrant collection configured for hybrid (dense + sparse) search."""

    def __init__(self, client: QdrantClient, collection: str, dim: int):
        self.client = client
        self.collection = collection
        self.dim = dim

    def ensure_collection(self) -> None:
        if self.client.collection_exists(self.collection):
            return
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config={
                DENSE: models.VectorParams(size=self.dim, distance=models.Distance.COSINE)
            },
            sparse_vectors_config={SPARSE: models.SparseVectorParams()},
        )

    def upsert(self, doc_id: str, filename: str, items: list[EmbeddedChunk]) -> int:
        points = [
            models.PointStruct(
                id=str(uuid.uuid5(_NAMESPACE, f"{doc_id}:{it.chunk.chunk_index}")),
                vector={
                    DENSE: it.dense,
                    SPARSE: models.SparseVector(
                        indices=it.sparse.indices, values=it.sparse.values
                    ),
                },
                payload={
                    "doc_id": doc_id,
                    "filename": filename,
                    "chunk_index": it.chunk.chunk_index,
                    "page_start": it.chunk.page_start,
                    "page_end": it.chunk.page_end,
                    "section": it.chunk.section,
                    "kind": it.chunk.kind,
                    "text": it.chunk.text,
                },
            )
            for it in items
        ]
        if points:
            self.client.upsert(self.collection, points=points, wait=True)
        return len(points)
