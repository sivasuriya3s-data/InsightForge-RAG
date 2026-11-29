"""Shared, lazily-built singletons. Tests override these via app.dependency_overrides."""

from functools import lru_cache

from qdrant_client import QdrantClient

from backend.agents.deps import AgentDeps
from backend.agents.llm import LLM, OllamaLLM
from backend.app.cache import SemanticCache, ValkeyKV
from backend.app.config import get_settings
from backend.app.limits import RunLimiter
from backend.guardrails.injection import (
    CompositeInjectionScanner,
    HeuristicInjectionScanner,
    LLMGuardInjectionScanner,
)
from backend.guardrails.pii import DEFAULT_ENTITIES, PresidioMasker
from backend.guardrails.service import Guardrails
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
    return OllamaLLM(
        s.ollama_base_url,
        s.ollama_model,
        callbacks=get_callbacks(s),
        timeout=s.llm_timeout_seconds,
        keep_alive=s.llm_keep_alive,
    )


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


@lru_cache
def get_guardrails() -> Guardrails:
    s = get_settings()
    scanners = [HeuristicInjectionScanner()]
    if s.injection_ml_enabled:
        scanners.append(LLMGuardInjectionScanner(s.injection_threshold))
    entities = tuple(e.strip() for e in s.pii_entities.split(",") if e.strip()) or DEFAULT_ENTITIES
    return Guardrails(PresidioMasker(entities), CompositeInjectionScanner(scanners))


@lru_cache
def get_cache() -> SemanticCache:
    s = get_settings()
    return SemanticCache(
        ValkeyKV(s.valkey_url), get_embedder(), s.cache_threshold, s.cache_ttl_seconds
    )


@lru_cache
def get_limiter() -> RunLimiter:
    return RunLimiter(get_settings().max_concurrent_runs)
