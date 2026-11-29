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

## Phase 5
- **PII**: Presidio with the small spaCy model (`en_core_web_sm`, pinned wheel in the `guardrails` group; the default `en_core_web_lg` is ~400MB). Default entities are structured identifiers only (email, phone, card, SSN, IP, IBAN, passport, crypto). PERSON/LOCATION are off by default because names are often the content users ask about; override with `PII_ENTITIES`. Masking happens on ingestion (before embedding/storage) and on queries (before the cache, the LLM or traces see them).
- **Injection**: two layers, cheap first: regex heuristics, then LLM Guard's ProtectAI deberta classifier (`INJECTION_ML_ENABLED`, threshold 0.9, ~700MB model downloaded on first use). The classifier caught paraphrased attacks the regexes missed. On queries a hit returns HTTP 400 before any model sees the text. On ingestion, flagged chunks are dropped (poisoned-document defence) and counted in the response.
- **Semantic cache**: Valkey, dense BGE-M3 embedding of the *masked* question, cosine >= 0.92 (`CACHE_THRESHOLD`), 24h TTL, newest 500 entries scanned linearly. Only grounded answers (with citations) are cached; approval flows are never cached; any ingest clears the cache. Valkey errors fail open (treated as a miss).
- Tests inject fake guardrails/cache via autouse overrides so the suite stays offline and fast; real Presidio always runs, the LLM Guard model test is opt-in (`RUN_ML_TESTS=1`).

## Phase 6
- **Golden set is human-reviewed**: `evals/draft_golden.py` drafts candidates (75% single-chunk, 25% two-chunk multi-hop) from ingested chunks; nothing is auto-promoted into `golden_dataset.json`. It ships empty because no documents have been chosen yet; `docs/results.md` says "not yet run" rather than showing invented numbers.
- **RAGAS 0.4**: Faithfulness, ResponseRelevancy (answer relevancy), LLMContextPrecisionWithReference, LLMContextRecall, judged by a local Ollama model (`--judge-model`) with BGE-M3 as the embedding model. Failed runs and unparseable judge outputs become NaN and are excluded from means; the report shows valid counts so noise is visible.
- **Langfuse**: scores are computed once in batch, then replayed through `run_experiment` as precomputed task outputs/evaluators so each system appears as a dataset run with per-item scores. Dataset items are keyed by golden id (idempotent).
- Ollama calls use `reasoning=False` (no Qwen3 thinking) to cut CPU latency and keep JSON outputs clean.

## Phase 7
- **Next.js 16 / React 19 / TypeScript 7**, App Router, no UI library: one page, five small components. The browser calls the FastAPI backend directly (`NEXT_PUBLIC_API_URL`, inlined at build time) with CORS restricted to the frontend origin (`CORS_ORIGINS`). A Next rewrite proxy was rejected because proxies tend to buffer SSE.
- **SSE over `fetch`** (EventSource cannot POST): own parser in `lib/sse.ts` with unit tests (`npm test`, Node's built-in runner) covering chunk-split events, CRLF and multi-byte characters.
- **Upload progress** uses XHR because `fetch` has no upload progress events. Progress is capped at 90% while the server parses/embeds, then 100% on the response.
- **Agent trace** shows a step when its node *finishes* (LangGraph `updates` stream mode); the latest step pulses while the run is active.
- **Approval screen** opens on the `interrupt` event, rejecting requires feedback, and a revised report re-opens it. Verified in a real browser (Playwright) against the real routers and graph with fake models.
- Port 3002 for the frontend (3000 is Langfuse, 3001 Grafana).

## Phase 9: UI redesign and connectivity
- **Direction** (impeccable seed, Operate mode): a survey-chart / atlas world applied only through type, palette, density and one signature move; navigation and controls stay standard. Chart-navy rail, warm chart-paper ground, survey-vermilion for marks, review and focus, bathymetric tint for selection; Newsreader for answers (they read like a report), Hanken Grotesk for the interface, IBM Plex Mono only for raw source passages. Light and dark themes from the same tokens.
- **Signature move, "benchmark linking"**: every citation is a numbered survey mark linked both ways to its card in the Sources tab (hover either side to light both; click to pin and expand the full passage).
- **No modals**: the approval gate is an inline review card in the conversation (the composer locks until you decide), and citations open in a persistent inspector instead of a drawer overlay.
- **Inspector** with Activity (ordered agent steps with client-side elapsed time, honest because events arrive on node completion) and Sources tabs; below 1180px it becomes a slide-over panel.
- **Connectivity**: `GET /health/deps` probes Postgres, Qdrant, Valkey, Ollama (including whether the configured model is pulled), SearXNG and Langfuse concurrently with timeouts. The UI polls `/health` every 8s and `/health/deps` every 30s, shows the state in a status pill, and disables the composer with an explanation when the API is unreachable.
- Verified in a real browser (Playwright, 25 checks): states, keyboard focus, offline, dark, 390px mobile with no horizontal scroll. Screenshots in `docs/images`.

## Phase 10: making CPU inference usable
- **Non-thinking model**: measured on this machine, `qwen3:4b` emits ~350 tokens of visible reasoning per call even with `think=false` (4.2 tok/s, so ~85-100 s for a one-word routing label). The default is now `qwen3:4b-instruct`. Every agent step also has a hard output cap (router 16 tokens, grader 40, rewriter 200, critic 250, writer 700).
- **One resident model, one request at a time** (`OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_NUM_PARALLEL=1`): with `keep_alive=30m`, two 3.5 GB models in a 10 GB WSL VM crashed the VM. Agent runs are also admission-controlled (`MAX_CONCURRENT_RUNS=1`, HTTP 429 with a clear message) and each LLM call has a timeout.
- **Idempotent uploads**: files are identified by SHA-256; an identical re-upload returns the existing document instead of re-running the (CPU-heavy) pipeline and duplicating chunks. `scripts/dedupe_documents.py` cleans up pre-existing duplicates.
- **BGE-M3 on plain `transformers`**: FlagEmbedding's loader conflicts with the `transformers` version LLM Guard pins, so the embedder is implemented directly (dense = normalised CLS, sparse = ReLU token weights from `sparse_linear.pt`).
