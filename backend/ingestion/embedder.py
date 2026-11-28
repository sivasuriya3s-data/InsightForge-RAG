"""Dense + sparse embeddings. BGE-M3 produces both in a single forward pass."""

from typing import Protocol

from backend.ingestion.models import SparseVector


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[tuple[list[float], SparseVector]]: ...


class BGEM3Embedder:
    def __init__(self, model_name: str = "BAAI/bge-m3", dim: int = 1024, use_fp16: bool = False):
        self.model_name = model_name
        self.dim = dim
        self.use_fp16 = use_fp16
        self._model = None

    def _load(self):
        if self._model is None:
            from FlagEmbedding import BGEM3FlagModel  # heavy optional dependency

            self._model = BGEM3FlagModel(self.model_name, use_fp16=self.use_fp16)
        return self._model

    def embed(self, texts: list[str]) -> list[tuple[list[float], SparseVector]]:
        if not texts:
            return []
        out = self._load().encode(
            texts, return_dense=True, return_sparse=True, return_colbert_vecs=False
        )
        results = []
        for dense, lex in zip(out["dense_vecs"], out["lexical_weights"], strict=True):
            sparse = SparseVector(
                indices=[int(k) for k in lex],
                values=[float(v) for v in lex.values()],
            )
            results.append(([float(x) for x in dense], sparse))
        return results
