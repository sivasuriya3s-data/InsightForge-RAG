# InsightForge

An open-source **agentic RAG** platform. Upload PDF, DOCX or CSV files and ask complex questions.
A LangGraph multi-agent system retrieves, verifies, and writes **cited** answers, and pauses for
human approval before releasing long reports. Everything runs locally from one
`docker compose up`; there are no paid APIs or SaaS dependencies.

| Cited answers, linked to their source | Review gate for long reports |
|---|---|
| ![Answer with benchmark citation and the source passage](docs/images/sources.png) | ![Inline review card pausing a long report](docs/images/review.png) |
| **Live backend connectivity** | **Dark theme** |
| ![Service status popover with a failing dependency](docs/images/connectivity.png) | ![Dark theme](docs/images/dark.png) |

*Screenshots come from the real frontend running against the real API routers and agent graph with
fake models, so no GPU or model downloads were needed to capture them.*

## How it works

```
Frontend (Next.js) ── REST + SSE ──► FastAPI  (guardrails · Valkey semantic cache · /metrics)
                                       │
        ingest ◄───────────────────────┴───────────────────────► query
   Presidio + injection scan                              LangGraph agent graph
   Docling parse → chunk                                  router → rewriter → retriever
   BGE-M3 dense+sparse → Qdrant                           → grader ─(weak? retry ×2, then SearXNG)
   metadata + CSV tables → Postgres                       → writer ⇄ critic (×2) → approval
                                                                │
                      LLM: Ollama (Qwen3)          Langfuse traces · Prometheus + Grafana
```

Full diagram: [docs/architecture.md](docs/architecture.md) · agent graph:
[docs/agent_graph.md](docs/agent_graph.md) · design decisions: [docs/decisions.md](docs/decisions.md)

**Ingestion.** Files are parsed (Docling for PDF/DOCX), chunked along section boundaries with
page and section metadata (tables kept whole), scanned for prompt injection (poisoned chunks are
dropped), PII-masked with Presidio, embedded with BGE-M3 (dense + sparse in one pass) and stored
in a hybrid-search Qdrant collection. CSVs are also loaded into Postgres for SQL analysis.

**Query.** The question is PII-masked and injection-scanned, then checked against the semantic
cache. Otherwise the agent graph runs:

| Step | What it does |
|---|---|
| Router | simple Q&A, multi-step research, SQL/data, or out of scope (refused) |
| Rewriter | multi-query expansion, or decomposition into sub-questions for research |
| Retriever | hybrid dense+sparse search with RRF fusion in Qdrant, then bge-reranker-v2-m3 |
| Grader | judges whether the passages can answer; weak results trigger a rewrite and retry (max 2), then a SearXNG web fallback |
| SQL analyst | read-only, validated, row-limited SQL over CSV tables; falls back to documents on failure |
| Writer | answers using only the sources, with inline `[n]` citations |
| Critic | checks every claim against the sources and loops back to the writer (max 2); otherwise flags the answer as unverified |
| Approval | long reports (or any query you mark) pause with `interrupt()` until a human approves or requests changes |

## Quick start

Requires Docker with Compose v2 (on Windows: Docker inside WSL2) and about 15 GB of disk for images
and models. A GPU is not required; the defaults are CPU-friendly.

```bash
cp .env.example .env
# replace every "change-me"; generate the encryption key with: openssl rand -hex 32
docker compose up -d --build
docker compose exec ollama ollama pull qwen3:4b      # one-time, ~2.5 GB
```

Open **http://localhost:3002**. First start downloads models in the background (BGE-M3,
the reranker, the injection classifier) into the `model_cache` volume; the first answer is slower
until that finishes (`docker compose logs -f backend` shows `warmup: ... ready`).

| Service | URL | Notes |
|---|---|---|
| App | http://localhost:3002 | upload, chat, citations, approvals |
| API | http://localhost:8000 | `/docs` for OpenAPI, `/metrics` for Prometheus |
| Langfuse | http://localhost:3000 (`LANGFUSE_PORT`) | login with `LANGFUSE_ADMIN_EMAIL`/`PASSWORD` from `.env`; project and keys are created automatically |
| Grafana | http://localhost:3001 | user `admin`, password `GRAFANA_ADMIN_PASSWORD`; dashboard "InsightForge overview" is pre-provisioned |
| Prometheus | http://localhost:9090 | |
| Qdrant | http://localhost:6333/dashboard | |

### API

```bash
curl -F file=@report.pdf localhost:8000/ingest
curl -N -X POST localhost:8000/query -H 'Content-Type: application/json' \
     -d '{"question": "How did revenue change in 2025?"}'          # SSE stream
curl -N -X POST localhost:8000/query/<thread_id>/resume -H 'Content-Type: application/json' \
     -d '{"approved": true}'                                        # after an `interrupt` event
curl -X POST localhost:8000/query/naive -H 'Content-Type: application/json' \
     -d '{"question": "..."}'                                       # single-shot RAG baseline
```

SSE events: `thread`, `node` (agent progress), `cache_hit`, `interrupt` (approval needed),
`answer` (text + citations), `error`.

## Configuration

All settings are environment variables (see [backend/app/config.py](backend/app/config.py)).
The ones you are most likely to change:

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:4b` | generator LLM (try `qwen3:8b` or a Mistral 7B if you have the RAM) |
| `CACHE_THRESHOLD` | `0.92` | cosine similarity needed for a semantic cache hit |
| `LONG_REPORT_WORDS` | `250` | research answers at least this long require approval |
| `INJECTION_ML_ENABLED` | `true` | LLM Guard classifier on top of the regex scanner (~700 MB model) |
| `PII_ENTITIES` | structured IDs | add `PERSON,LOCATION` to mask names too |
| `CORS_ORIGINS` | `localhost:3002` | origins allowed to call the API from a browser |
| `MCP_SERVERS` | `{}` | JSON map of MCP servers the API can list tools from |
| `WARMUP_MODELS` | `true` | load models in the background at startup |

## Development

```bash
uv sync                              # core + dev dependencies
uv run pytest                        # ~140 tests, fully offline
uv run ruff check .
uv sync --group ingestion --group guardrails --group eval   # heavy groups, when you need them

cd frontend && npm ci && npm run dev    # http://localhost:3002
npm run typecheck && npm test
```

Optional tests that need real services are skipped by default:

```bash
TEST_POSTGRES_DSN=postgresql://user:pw@localhost:5432/db uv run pytest   # SQL tool, CSV loader, repo
RUN_ML_TESTS=1 uv run pytest tests/test_guardrails.py                   # real injection classifier
```

CI definitions for Woodpecker ([.woodpecker.yml](.woodpecker.yml)) and Forgejo Actions
([.forgejo/workflows/ci.yml](.forgejo/workflows/ci.yml)) run lint, tests, and the frontend build.

## Evaluation: naive vs agentic RAG

[docs/results.md](docs/results.md) is where the comparison lands. **It has not been run yet**:
that needs documents you choose and a human-reviewed golden set, and this repository does not
invent numbers.

```bash
uv run python -m evals.draft_golden --n 40     # drafts candidate Q&A; review every item
# copy approved items into evals/golden_dataset.json
uv run python -m evals.run_ragas               # RAGAS: faithfulness, answer relevancy,
                                               # context precision, context recall
```

It runs both systems over the golden set, scores them with a local Ollama judge, pushes each
system as a dataset run to Langfuse, and rewrites `docs/results.md`.

## Observability

- **Langfuse** traces every LLM call (LangChain callback) and the agent runs; evaluation runs show
  up as dataset runs with per-question scores.
- **Prometheus/Grafana**: HTTP rate/latency/errors, per-node agent latency, LLM calls and latency,
  cache hit ratio, guardrail events, and ingested chunks.

## Project layout

```
backend/
  app/            FastAPI app, config, dependency wiring, semantic cache, API routers
  ingestion/      parser (Docling/CSV), chunker, BGE-M3 embedder, CSV→Postgres loader, pipeline
  retrieval/      Qdrant hybrid store, RRF search, reranker
  agents/         LangGraph state, nodes/ (one function per node), prompts/, graph, checkpointer
  tools/          SQL analyst, SearXNG search, MCP client
  guardrails/     Presidio PII masking, injection scanners
  observability/  Langfuse setup, Prometheus metrics
evals/            golden set tooling, naive baseline, RAGAS runner, report
frontend/         Next.js app
docker/           Dockerfile, Prometheus, Grafana (provisioned dashboard), SearXNG config
docs/             architecture, agent graph, decisions, results
tests/
```

## Known limitations

- Answers arrive as one event per run, not token-by-token; the live trace shows agent progress.
- The semantic cache scans the 500 newest entries linearly. Fine for hundreds of entries, not millions.
- `SQL` tool safety is layered (validation, read-only transaction, timeout, row limit), but a
  dedicated read-only Postgres role limited to the `csv_data` schema would be the next hardening step.
- Small local models (4B) make weaker routers, critics and RAGAS judges than large ones; expect
  noisy evaluation scores and use a stronger `--judge-model` when you can.
- Docling's PDF models and the BGE/LLM Guard models are downloaded on first use. Offline
  deployments need to pre-seed the `model_cache` volume.
