# Architecture

```
┌────────────────────────────────────────────────────────────┐
│ Frontend: Next.js (or Streamlit)                           │
│ Upload · Streaming chat · Citations · Approve report       │
└──────────────────────────┬─────────────────────────────────┘
                           │ REST + SSE
┌──────────────────────────▼─────────────────────────────────┐
│ API: FastAPI                                               │
│ Guardrails (Presidio, LLM Guard) · Valkey semantic cache   │
└─────────┬─────────────────────────────────────┬────────────┘
          │ ingest                              │ query
┌─────────▼───────────────┐      ┌──────────────▼─────────────┐
│ Ingestion pipeline      │      │ LangGraph agent graph      │
│ Docling → chunk →       │      │ Router → Rewriter →        │
│ bge-m3 embed → Qdrant   │      │ Retriever → Grader →       │
│ + metadata in Postgres  │      │ Tools → Writer → Critic →  │
└─────────┬───────────────┘      │ Human approval             │
          │                      └──────┬──────────┬──────────┘
┌─────────▼───────────────┐             │          │
│ Qdrant (dense + sparse) │◄────────────┘          │
│ PostgreSQL (metadata,   │◄───────────────────────┤
│ SQL tool, checkpoints)  │                        │
└─────────────────────────┘      ┌─────────────────▼──────────┐
                                 │ LLM serving: Ollama / vLLM │
                                 │ Qwen3 or Mistral           │
                                 │ SearXNG (web fallback)     │
                                 └─────────────────┬──────────┘
                                                   │
┌──────────────────────────────────────────────────▼─────────┐
│ Observability: Langfuse (traces, evals, cost)              │
│ Prometheus + Grafana (system metrics)                      │
└────────────────────────────────────────────────────────────┘
```
