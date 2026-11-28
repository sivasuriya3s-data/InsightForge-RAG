# InsightForge

Open-source agentic RAG platform: upload documents, ask complex questions, and get cited answers
from a LangGraph multi-agent system. See [CLAUDE.md](CLAUDE.md) for project rules.

## Architecture

```
Frontend (Next.js) -- REST + SSE --> FastAPI (guardrails, Valkey semantic cache)
   ingest: Docling -> chunk -> bge-m3 -> Qdrant (+ metadata in Postgres)
   query:  LangGraph  Router -> Rewriter -> Retriever -> Grader -> Tools -> Writer -> Critic -> Human approval
   LLM: Ollama / vLLM (Qwen3 or Mistral)   Web fallback: SearXNG
   Observability: Langfuse (traces/evals) + Prometheus/Grafana (metrics)
```

Full diagram: [docs/architecture.md](docs/architecture.md).

## Quick start (Docker in WSL)

```bash
cp .env.example .env            # then replace every "change-me"
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:4b
curl localhost:8000/health
```

| Service | URL |
|---|---|
| Backend | http://localhost:8000 |
| Langfuse | http://localhost:3000 |
| Grafana | http://localhost:3001 |
| Prometheus | http://localhost:9090 |
| Qdrant | http://localhost:6333 |

## Development

```bash
uv sync                  # core + dev
uv run pytest
uv run ruff check .
uv sync --group ingestion   # heavy groups, added per phase
```

## Status

Phase 0 (scaffold) done. Phases 1-8 are tracked in the project plan.
