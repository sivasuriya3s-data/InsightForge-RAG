from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "InsightForge"
    app_version: str = "0.1.0"
    environment: str = "dev"

    # Postgres (app metadata + LangGraph checkpoints)
    postgres_host: str = "postgres"
    postgres_port: int = 5432
    postgres_user: str = "insightforge"
    postgres_password: SecretStr = SecretStr("change-me")
    postgres_db: str = "insightforge"

    # Qdrant
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "documents"

    # Embeddings / chunking
    embedding_model: str = "BAAI/bge-m3"
    embedding_dim: int = 1024
    reranker_model: str = "BAAI/bge-reranker-v2-m3"
    retrieve_k: int = 20
    rerank_top_k: int = 5
    chunk_max_tokens: int = 700
    chunk_overlap_tokens: int = 80

    # Valkey (semantic cache)
    valkey_url: str = "redis://valkey:6379/0"

    # LLM serving
    ollama_base_url: str = "http://ollama:11434"
    ollama_model: str = "qwen3:4b-instruct"

    warmup_models: bool = True  # load embedder/reranker/guardrail models in the background

    # Agent behaviour
    max_concurrent_runs: int = 1  # agent runs at once; Ollama serves one request at a time
    llm_keep_alive: str = "30m"  # how long Ollama keeps the model in memory between calls
    llm_timeout_seconds: int = 300  # per LLM call; Ollama aborts generation when we disconnect
    checkpointer: str = "postgres"  # "postgres" | "memory" (dev only; not durable)
    long_report_words: int = 250
    sql_row_limit: int = 100

    # CORS: origins allowed to call the API from a browser (comma-separated)
    cors_origins: str = "http://localhost:3002,http://127.0.0.1:3002"

    # Guardrails / cache
    injection_ml_enabled: bool = True  # LLM Guard classifier (downloads a model on first use)
    injection_threshold: float = 0.9
    pii_entities: str = ""  # comma-separated override of the default Presidio entity list
    cache_threshold: float = 0.92
    cache_ttl_seconds: int = 86400

    # MCP servers (JSON object; see backend/tools/mcp_client.py)
    mcp_servers: str = "{}"

    # Web search fallback
    searxng_url: str = "http://searxng:8080"

    # Langfuse
    langfuse_host: str = "http://langfuse-web:3000"
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")

    @property
    def postgres_dsn(self) -> str:
        pw = self.postgres_password.get_secret_value()
        return (
            f"postgresql://{self.postgres_user}:{pw}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
