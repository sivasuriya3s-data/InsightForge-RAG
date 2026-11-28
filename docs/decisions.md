# Architecture decisions

## Phase 0
- **Own git repo** in `InsightForge/` (the parent home-directory repo is unrelated).
- **uv dependency groups**: core install is light; `ingestion`, `guardrails`, `eval` groups are
  installed by the phase that needs them to avoid torch/docling/llm-guard version conflicts.
- **Ollama on CPU**: no NVIDIA GPU on the dev machine, so default model is `qwen3:4b`.
- **Langfuse v3** self-hosted (needs ClickHouse, MinIO, its own Postgres and Valkey).
- **Docker runs inside WSL (Ubuntu)**; all compose commands are run from WSL.
- Prometheus scrapes `backend:8000/metrics`, which is added in Phase 8 (target shows down until then).
- Some images (`searxng`, `minio`) use `latest` because I could not confirm stable tags; pin before Phase 8.

## Phase 1
- **Parsing**: Docling for PDF/DOCX (lazy import), stdlib `csv` for CSV (rows batched 20 per table element).
- **Chunking**: pure-Python, section-bounded, tables kept whole (oversized tables split by rows with header repeated), 700-token max / 80 overlap. Token count is a word-based estimate (words x 1.3) to avoid loading a tokenizer.
- **Qdrant**: one collection, named vectors `dense` (1024, cosine) and `sparse` (BGE-M3 lexical weights). Point IDs are uuid5(doc_id:chunk_index).
- **Postgres** stores document metadata only (`documents` table, auto-created). CSV tables into Postgres for the SQL tool are deferred to Phase 4.
- **Torch** is pinned to the CPU wheel index so the backend image doesn't pull CUDA libraries.
- Tests use a fake embedder and in-memory Qdrant; the Docling PDF test is skipped unless the `ingestion` group is installed.
