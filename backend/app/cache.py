"""Semantic answer cache on Valkey: reuse an answer when a new question is close enough."""

import json
import logging
import time
import uuid
from typing import Any, Protocol

import numpy as np

from backend.ingestion.embedder import Embedder
from backend.observability.metrics import CACHE_LOOKUPS

log = logging.getLogger(__name__)
MAX_SCAN = 500  # newest entries compared per lookup (linear scan: fine for a few hundred)


class KV(Protocol):
    def set(self, key: str, value: bytes, ttl: int) -> None: ...
    def get(self, key: str) -> bytes | None: ...
    def keys(self, prefix: str) -> list[str]: ...
    def delete(self, keys: list[str]) -> None: ...


class ValkeyKV:
    def __init__(self, url: str):
        import valkey

        self._r = valkey.Valkey.from_url(url)

    def set(self, key: str, value: bytes, ttl: int) -> None:
        self._r.set(key, value, ex=ttl)

    def get(self, key: str) -> bytes | None:
        return self._r.get(key)

    def keys(self, prefix: str) -> list[str]:
        return [k.decode() if isinstance(k, bytes) else k for k in self._r.scan_iter(f"{prefix}*")]

    def delete(self, keys: list[str]) -> None:
        if keys:
            self._r.delete(*keys)


class InMemoryKV:
    def __init__(self) -> None:
        self.data: dict[str, tuple[bytes, float]] = {}

    def set(self, key: str, value: bytes, ttl: int) -> None:
        self.data[key] = (value, time.time() + ttl)

    def get(self, key: str) -> bytes | None:
        v = self.data.get(key)
        return v[0] if v and v[1] > time.time() else None

    def keys(self, prefix: str) -> list[str]:
        return [k for k in self.data if k.startswith(prefix) and self.get(k) is not None]

    def delete(self, keys: list[str]) -> None:
        for k in keys:
            self.data.pop(k, None)


class SemanticCache:
    """Fails open: any cache/Valkey error is logged and treated as a miss."""

    def __init__(
        self,
        kv: KV,
        embedder: Embedder,
        threshold: float = 0.92,
        ttl: int = 86400,
        namespace: str = "sc:",
    ):
        self.kv, self.embedder = kv, embedder
        self.threshold, self.ttl, self.ns = threshold, ttl, namespace

    def _embed(self, text: str) -> np.ndarray:
        (dense, _), = self.embedder.embed([text])
        v = np.asarray(dense, dtype=np.float32)
        return v / (np.linalg.norm(v) or 1.0)

    def get(self, question: str) -> dict[str, Any] | None:
        try:
            q = self._embed(question)
            best, best_sim = None, -1.0
            for key in self.kv.keys(self.ns)[:MAX_SCAN]:
                raw = self.kv.get(key)
                if raw is None:
                    continue
                entry = json.loads(raw)
                sim = float(np.dot(q, np.asarray(entry["emb"], dtype=np.float32)))
                if sim > best_sim:
                    best, best_sim = entry, sim
            if best is not None and best_sim >= self.threshold:
                CACHE_LOOKUPS.labels("hit").inc()
                return {**best["payload"], "cache_similarity": round(best_sim, 4)}
        except Exception:  # noqa: BLE001
            log.warning("semantic cache lookup failed", exc_info=True)
        CACHE_LOOKUPS.labels("miss").inc()
        return None

    def put(self, question: str, payload: dict[str, Any]) -> None:
        try:
            entry = {"q": question, "emb": self._embed(question).tolist(), "payload": payload}
            self.kv.set(f"{self.ns}{uuid.uuid4().hex}", json.dumps(entry).encode(), self.ttl)
        except Exception:  # noqa: BLE001
            log.warning("semantic cache write failed", exc_info=True)

    def clear(self) -> None:
        try:
            self.kv.delete(self.kv.keys(self.ns))
        except Exception:  # noqa: BLE001
            log.warning("semantic cache clear failed", exc_info=True)
