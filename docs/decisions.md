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
