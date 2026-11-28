# InsightForge
Agentic RAG platform: users upload documents and ask complex questions;
a LangGraph multi-agent system retrieves, verifies, and writes cited answers.

## Hard rules
- Open-source components ONLY. No OpenAI, Cohere, Tavily, LangSmith, or any paid SaaS.
- Python 3.11+, type hints everywhere, Pydantic v2, async FastAPI.
- Every service runs via docker-compose; `docker compose up` must work.
- Config via environment variables (pydantic-settings), no hardcoded secrets.
- Every LangGraph node is a small, separately testable function.
- Every LLM call is traced to Langfuse.
- Write pytest tests for each module; run ruff before finishing a task.

## Stack
LangChain, LangGraph (Postgres checkpointer), Docling, bge-m3, bge-reranker-v2-m3,
Qdrant (hybrid), PostgreSQL, Ollama/vLLM (Qwen3-8B or Mistral 7B), SearXNG,
FastAPI + SSE, Next.js, Valkey, Presidio, LLM Guard, RAGAS, Langfuse, Prometheus/Grafana.

## Workflow
- Work one phase at a time. Plan first, wait for approval, then implement.
- Commit after each completed phase with a clear message.
- Update docs/decisions.md with any architectural choice made.
