from dataclasses import replace
from typing import Protocol

from backend.retrieval.models import RetrievedChunk


class Reranker(Protocol):
    def rerank(
        self, query: str, chunks: list[RetrievedChunk], top_k: int
    ) -> list[RetrievedChunk]: ...


class NoopReranker:
    """Keeps retrieval order. Used when the reranker model is unavailable (tests, low RAM)."""

    def rerank(self, query: str, chunks: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        return chunks[:top_k]


class BGEReranker:
    """bge-reranker-v2-m3 cross-encoder (FlagEmbedding, loaded lazily)."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-v2-m3", use_fp16: bool = False):
        self.model_name = model_name
        self.use_fp16 = use_fp16
        self._model = None

    def _load(self):
        if self._model is None:
            from FlagEmbedding import FlagReranker  # heavy optional dependency

            self._model = FlagReranker(self.model_name, use_fp16=self.use_fp16)
        return self._model

    def rerank(self, query: str, chunks: list[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
        if not chunks:
            return []
        scores = self._load().compute_score([[query, c.text] for c in chunks], normalize=True)
        if isinstance(scores, float):
            scores = [scores]
        ranked = sorted(zip(chunks, scores, strict=True), key=lambda x: x[1], reverse=True)
        return [replace(c, score=float(s)) for c, s in ranked[:top_k]]
