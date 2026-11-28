from dataclasses import dataclass, field
from typing import Any

from backend.agents.llm import LLM
from backend.retrieval.hybrid import HybridRetriever
from backend.retrieval.reranker import Reranker
from backend.tools.web_search import WebSearcher


@dataclass
class AgentDeps:
    llm: LLM
    retriever: HybridRetriever
    reranker: Reranker
    web: WebSearcher
    retrieve_k: int = 20
    top_k: int = 5
    max_retrieval_retries: int = 2
    max_writer_loops: int = 2
    max_approval_rounds: int = 2
    long_report_words: int = 250
    sql: Any = None  # SQLAnalyst (Phase 4)
    extras: dict = field(default_factory=dict)
