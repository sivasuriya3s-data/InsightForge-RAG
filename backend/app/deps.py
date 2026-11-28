"""Shared, lazily-built singletons. Tests override these via app.dependency_overrides."""

from functools import lru_cache

from qdrant_client import QdrantClient

from backend.agents.deps import AgentDeps
from backend.agents.llm import LLM, OllamaLLM
from backend.app.config import get_settings
from backend.ingestion.embedder import BGEM3Embedder, Embedder
from backend.observability.langfuse_setup import get_callbacks
from backend.retrieval.hybrid import HybridRetriever
from backend.retrieval.qdrant_store import QdrantStore
from backend.retrieval.reranker import BGEReranker, Reranker
from backend.tools.mcp_client import MCPServerConfig, MCPToolClient
from backend.tools.sql_tool import PostgresSQLExecutor, SQLAnalyst
from backend.tools.web_search import SearxngSearch


@lru_cache
def get_embedder() -> Embedder:
    s = get_settings()
    return BGEM3Embedder(s.embedding_model, s.embedding_dim)


@lru_cache
def get_qdrant() -> QdrantClient:
    return QdrantClient(url=get_settings().qdrant_url)


@lru_cache
def get_store() -> QdrantStore:
    s = get_settings()
    return QdrantStore(get_qdrant(), s.qdrant_collection, s.embedding_dim)


@lru_cache
def get_retriever() -> HybridRetriever:
    s = get_settings()
    return HybridRetriever(get_qdrant(), s.qdrant_collection, get_embedder())


@lru_cache
def get_reranker() -> Reranker:
    return BGEReranker(get_settings().reranker_model)


@lru_cache
def get_llm() -> LLM:
    s = get_settings()
    return OllamaLLM(s.ollama_base_url, s.ollama_model, callbacks=get_callbacks(s))


def make_agent_deps() -> AgentDeps:
    s = get_settings()
    llm = get_llm()
    return AgentDeps(
        llm=llm,
        retriever=get_retriever(),
        reranker=get_reranker(),
        web=SearxngSearch(s.searxng_url),
        retrieve_k=s.retrieve_k,
        top_k=s.rerank_top_k,
        long_report_words=s.long_report_words,
        sql=SQLAnalyst(PostgresSQLExecutor(s.postgres_dsn), llm, s.sql_row_limit),
    )


@lru_cache
def get_mcp_client() -> MCPToolClient:
    import json

    raw = json.loads(get_settings().mcp_servers or "{}")
    return MCPToolClient({k: MCPServerConfig(**v) for k, v in raw.items()})
