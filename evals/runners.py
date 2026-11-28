"""Run the naive baseline and the agentic graph over a golden dataset."""

import time
import uuid
from dataclasses import dataclass, field

from backend.agents.llm import LLM
from backend.retrieval.hybrid import HybridRetriever
from evals.baseline_naive_rag import naive_rag
from evals.golden import GoldenItem


@dataclass
class RunRecord:
    item_id: str
    question: str
    answer: str = ""
    contexts: list[str] = field(default_factory=list)
    latency_s: float = 0.0
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.answer.strip())


def run_naive(items: list[GoldenItem], retriever: HybridRetriever, llm: LLM, k: int = 5):
    out = []
    for it in items:
        rec = RunRecord(it.id, it.question)
        t = time.perf_counter()
        try:
            res = naive_rag(it.question, retriever, llm, k)
            rec.answer, rec.contexts = res.answer, [c.text for c in res.contexts]
        except Exception as exc:  # noqa: BLE001 - one bad item must not abort the run
            rec.error = f"{type(exc).__name__}: {exc}"
        rec.latency_s = time.perf_counter() - t
        out.append(rec)
    return out


def run_agentic(items: list[GoldenItem], graph):
    out = []
    for it in items:
        rec = RunRecord(it.id, it.question)
        t = time.perf_counter()
        try:
            cfg = {"configurable": {"thread_id": f"eval-{uuid.uuid4().hex}"}}
            state = graph.invoke({"question": it.question}, cfg)
            rec.answer = state.get("answer", "")
            rec.contexts = [d["text"] for d in state.get("docs", [])]
        except Exception as exc:  # noqa: BLE001
            rec.error = f"{type(exc).__name__}: {exc}"
        rec.latency_s = time.perf_counter() - t
        out.append(rec)
    return out
