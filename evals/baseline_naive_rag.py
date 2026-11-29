"""Naive RAG baseline: ONE retrieve, ONE generate. The yardstick for the agentic graph."""

from dataclasses import dataclass

from backend.agents.context import format_context
from backend.agents.llm import LLM
from backend.observability.langfuse_setup import traced
from backend.retrieval.hybrid import HybridRetriever
from backend.retrieval.models import RetrievedChunk

SYSTEM = (
    "Answer the question using only the numbered context. "
    "If the context does not contain the answer, say you don't know."
)


@dataclass
class NaiveResult:
    answer: str
    contexts: list[RetrievedChunk]


def naive_rag(question: str, retriever: HybridRetriever, llm: LLM, k: int = 5) -> NaiveResult:
    contexts = retriever.search(question, limit=k)
    answer = llm.invoke(
        SYSTEM, f"Context:\n{format_context(contexts)}\n\nQuestion: {question}", max_tokens=700
    )
    return NaiveResult(answer=answer, contexts=contexts)


naive_rag = traced("naive_rag")(naive_rag)
