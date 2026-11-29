"""Dense + sparse embeddings from BGE-M3, implemented directly on `transformers`.

FlagEmbedding's own loader is not used here: it passes `dtype=` to `from_pretrained`, which the
`transformers` version pinned by llm-guard (4.51.x) rejects. The BGE-M3 recipe is small:
  dense  = L2-normalised hidden state of the first ([CLS]) token
  sparse = relu(sparse_linear(hidden state)) per token, max-pooled per token id, special tokens
           dropped (weights file `sparse_linear.pt` ships with the model repo)
"""

from collections.abc import Sequence
from typing import Protocol

from backend.ingestion.models import SparseVector


class Embedder(Protocol):
    dim: int

    def embed(self, texts: list[str]) -> list[tuple[list[float], SparseVector]]: ...


def lexical_weights(
    weights: Sequence[float], token_ids: Sequence[int], skip_ids: set[int]
) -> SparseVector:
    """Max-pool per-token weights by token id; drop special tokens and zero weights."""
    best: dict[int, float] = {}
    for tid, w in zip(token_ids, weights, strict=True):
        if tid in skip_ids or w <= 0:
            continue
        if w > best.get(tid, 0.0):
            best[tid] = float(w)
    return SparseVector(indices=list(best), values=list(best.values()))


class BGEM3Embedder:
    def __init__(
        self,
        model_name: str = "BAAI/bge-m3",
        dim: int = 1024,
        max_length: int = 1024,
        batch_size: int = 8,
    ):
        self.model_name = model_name
        self.dim = dim
        self.max_length = max_length
        self.batch_size = batch_size
        self._loaded = None

    def _load(self):
        if self._loaded is None:
            import torch
            from huggingface_hub import hf_hub_download
            from transformers import AutoModel, AutoTokenizer

            tok = AutoTokenizer.from_pretrained(self.model_name)
            model = AutoModel.from_pretrained(self.model_name).eval()
            head = torch.nn.Linear(model.config.hidden_size, 1)
            weights_file = hf_hub_download(self.model_name, "sparse_linear.pt")
            head.load_state_dict(torch.load(weights_file, map_location="cpu"))
            skip = {tok.cls_token_id, tok.eos_token_id, tok.pad_token_id, tok.unk_token_id}
            self._loaded = (tok, model, head.eval(), skip)
        return self._loaded

    def embed(self, texts: list[str]) -> list[tuple[list[float], SparseVector]]:
        if not texts:
            return []
        import torch

        tok, model, head, skip = self._load()
        results: list[tuple[list[float], SparseVector]] = []
        for i in range(0, len(texts), self.batch_size):
            batch = texts[i : i + self.batch_size]
            enc = tok(
                batch,
                padding=True,
                truncation=True,
                max_length=self.max_length,
                return_tensors="pt",
            )
            with torch.inference_mode():
                hidden = model(**enc).last_hidden_state
                dense = torch.nn.functional.normalize(hidden[:, 0], dim=-1)
                weights = torch.relu(head(hidden)).squeeze(-1)
            for row in range(len(batch)):
                mask = enc["attention_mask"][row].bool()
                ids = enc["input_ids"][row][mask].tolist()
                sparse = lexical_weights(weights[row][mask].tolist(), ids, skip)
                results.append(([float(x) for x in dense[row].tolist()], sparse))
        return results
