# Architecture decisions

## Phase 0
- **Own git repo** in `InsightForge/` (the parent home-directory repo is unrelated).
- **uv dependency groups**: core install is light; `ingestion`, `guardrails`, `eval` groups are
  installed by the phase that needs them to avoid torch/docling/llm-guard version conflicts.
- **Ollama on CPU**: no NVIDIA GPU on the dev machine, so default model is `qwen3:4b`.
- **Langfuse v3** self-hosted (needs ClickHouse, MinIO, its own Postgres and Valkey).
- **Docker runs inside WSL (Ubuntu)**; all compose commands are run from WSL.
- Prometheus scrapes `backend:8000/metrics`, which is added in Phase 8 (target shows down until then).
- Some images (`searxng`, and `cgr.dev/chainguard/minio` — Docker Hub `minio/minio` no longer exists) use `latest` because I could not confirm stable tags; pin before Phase 8.

## Phase 1
- **Parsing**: Docling for PDF/DOCX (lazy import), stdlib `csv` for CSV (rows batched 20 per table element).
- **Chunking**: pure-Python, section-bounded, tables kept whole (oversized tables split by rows with header repeated), 700-token max / 80 overlap. Token count is a word-based estimate (words x 1.3) to avoid loading a tokenizer.
- **Qdrant**: one collection, named vectors `dense` (1024, cosine) and `sparse` (BGE-M3 lexical weights). Point IDs are uuid5(doc_id:chunk_index).
- **Postgres** stores document metadata only (`documents` table, auto-created). CSV tables into Postgres for the SQL tool are deferred to Phase 4.
- **Torch** is pinned to the CPU wheel index so the backend image doesn't pull CUDA libraries.
- Tests use a fake embedder and in-memory Qdrant; the Docling PDF test is skipped unless the `ingestion` group is installed.

## Phase 2
- **Hybrid search**: Qdrant-side `query_points` with two prefetches (dense, sparse) fused by RRF.
- **Reranker**: bge-reranker-v2-m3 via FlagEmbedding (lazy); `NoopReranker` for tests.
- **Naive baseline** (`evals/baseline_naive_rag.py`): one hybrid retrieve (k=5, no rerank) + one generate.
- **LLM interface**: `LLM.invoke(system, user)` Protocol; `OllamaLLM` strips Qwen3 `<think>` blocks.
- **Langfuse**: `get_callbacks()` attaches the LangChain handler to every Ollama call; `traced()` wraps non-LLM functions. Both no-op when keys are unset.

## Phase 3
- **Graph**: router -> rewriter (multi-query, or decomposition for `research`) -> retriever (per-query hybrid, merge, rerank) -> grader. Weak retrieval loops grader -> bump_retry -> rewriter at most 2 times, then falls back to SearXNG, then writes.
- **Writer/Critic**: writer cites `[n]`; critic checks faithfulness and loops back to the writer at most 2 times. If still unsupported, the answer gets a transparent "could not be verified" note instead of being silently returned.
- **Nodes** are plain functions `node(state, deps)` bound with `functools.partial`; state holds only JSON-safe data so the Postgres checkpointer can persist it.
- Grader judges the passage set as a whole (one LLM call) rather than per passage, to keep CPU latency down.
- Unparseable grader output counts as "not relevant" (safe: triggers retry); unparseable critic output counts as "supported" (never blocks an answer).
- Diagram exported to `docs/agent_graph.md` (`python -m backend.agents.export_mermaid`).

## Phase 4
- **SQL tool**: CSVs are also loaded into Postgres schema `csv_data` (types inferred: BIGINT / DOUBLE PRECISION / TEXT). Queries pass three layers: sqlglot validation (single SELECT, allowed tables only, no `pg_*`/`lo_*`/`dblink`/`set_config`, no locks/INTO), forced row limit by wrapping in `SELECT * FROM (...) LIMIT n`, and a read-only transaction + `statement_timeout` + fixed `search_path` set on the connection. Production hardening still worth doing: a dedicated read-only DB role limited to `csv_data`.
- **SQL failure** (no tables, invalid SQL after one repair attempt) falls back to document retrieval instead of failing the request.
- **Human approval**: `interrupt()` in the `approval` node for `research` answers of >= 250 words, or any query with `require_approval`. Rejection feedback routes back to the writer with a fresh writer/critic budget; at most 2 rejection rounds. Verified against a real Postgres checkpointer, including resume after a simulated restart.
- **MCP client** uses the official `mcp` SDK (pinned `<2`; 2.x renamed the server API). Connections are opened per call. Only tool *listing* is exposed over HTTP (`GET /mcp/tools`); arbitrary tool invocation is deliberately not exposed to API callers.
- **Streaming**: `/query` streams node-progress events and the final answer over SSE; the answer arrives as one event (not token-by-token).
- **Windows note**: psycopg async needs the selector event loop on Windows; irrelevant in the Linux container.
