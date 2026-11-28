"""Load heavy models in the background at startup so the first user request isn't slow."""

import logging

from backend.app.deps import get_embedder, get_guardrails, get_reranker
from backend.retrieval.models import RetrievedChunk

log = logging.getLogger(__name__)


def warmup_models() -> None:
    """Blocking; run in a thread. Failures are logged, never fatal (models load lazily anyway)."""
    steps = {
        "embedder": lambda: get_embedder().embed(["warmup"]),
        "reranker": lambda: get_reranker().rerank(
            "warmup", [RetrievedChunk("warmup", "w", "w", 0)], 1
        ),
        "guardrails": lambda: get_guardrails().check_query("warmup"),
    }
    for name, step in steps.items():
        try:
            step()
            log.info("warmup: %s ready", name)
        except Exception:  # noqa: BLE001
            log.warning("warmup: %s failed (will load on first use)", name, exc_info=True)
