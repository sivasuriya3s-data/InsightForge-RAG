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
fake models, so they could be captured without a GPU or model downloads.*

## What makes it different

- **It shows its work.** Every answer carries numbered citations. Hover or click one and the exact
  source passage (file, page, section) lights up in the Sources panel; the Activity panel lists every
  agent step with timing.
- **It checks itself.** A critic pass verifies each claim against the sources and sends the answer
  back for revision. If it still can't verify, the answer says so.
- **Humans stay in the loop.** Long reports pause on an inline review card until you approve or
  request changes. Nothing is released before that.
- **Safe by default.** PII is masked before anything is embedded, stored, cached or sent to the model.
  Prompt-injection attempts are blocked, and poisoned document chunks are dropped at ingestion.
- **Honest connectivity.** The status pill in the app probes every backing service live and tells
  you what to run when one is down.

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
page and section metadata (tables kept whole), scanned for prompt injection, PII-masked with
Presidio, embedded with BGE-M3 (dense + sparse in one pass) and stored in a hybrid-search Qdrant
collection. CSVs are also loaded into Postgres for SQL analysis.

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

## Requirements

| | Minimum | Notes |
|---|---|---|
| Docker | Compose v2 | On Windows, run Docker **inside WSL2** (see [WSL notes](#windows--wsl2-notes)) |
| RAM | **16 GB machine**, 10 GB+ for Docker/WSL | The full stack is heavy. Measured on a dev machine: Ollama with `qwen3:4b-instruct` loaded ≈ 3 GB, backend ≈ 1.5 GB, Langfuse web ≈ 0.7 GB, plus ClickHouse, Postgres, Qdrant and the rest |
| Disk | ~25 GB, plus **20 GB+ free headroom on the Windows drive** | Images ~12 GB, models ~10 GB (BGE-M3, reranker, injection classifier, Docling, Qwen3). On Windows, WSL's virtual disk grows on demand and **crashes the whole VM if the host drive runs full** (see [Troubleshooting](#troubleshooting)) |
| GPU | not required | The defaults are CPU-only, so answers are slow (see [Performance](#performance)) |

If your machine is short on RAM, close other containers while using it, or run without Langfuse
(about 2 GB) by removing it from the compose file's `backend.depends_on`.

## Quick start

```bash
cp .env.example .env
# replace every "change-me"; generate the encryption key with: openssl rand -hex 32
sh scripts/deploy.sh                       # builds, starts, waits until healthy, runs checks
docker compose exec ollama ollama pull qwen3:4b-instruct      # one-time, ~2.5 GB
```

`scripts/deploy.sh` is `docker compose up -d --build` plus a wait for every container to report
healthy and a connectivity check. Use `sh scripts/deploy.sh --no-build` to skip the build.

Open **http://localhost:3002**. The first start downloads models in the background into the
`model_cache` volume (`docker compose logs -f backend` shows `warmup: ... ready`). The status pill in
the app turns green when everything, including the Ollama model, is connected.

| Service | URL | Notes |
|---|---|---|
| App | http://localhost:3002 | upload, chat, citations, approvals |
| API | http://localhost:8000 | `/docs` OpenAPI, `/health`, `/health/deps`, `/metrics` |
| Langfuse | http://localhost:3000 (`LANGFUSE_PORT`) | log in with `LANGFUSE_ADMIN_EMAIL` / `LANGFUSE_ADMIN_PASSWORD`; the project and API keys are created automatically |
| Grafana | http://localhost:3001 | user `admin`, password `GRAFANA_ADMIN_PASSWORD`; "InsightForge overview" is pre-provisioned |
| Prometheus | http://localhost:9090 | |
| Qdrant | http://localhost:6333/dashboard | |
| Ollama | http://localhost:11434 (`OLLAMA_PORT`) | |

Ports 3000 and 11434 are common. If something else already uses them, set `LANGFUSE_PORT` and
`OLLAMA_PORT` in `.env` (for example `3005` and `11435`) before starting.

### Using the app

1. **Add documents** in the Library (left). Each file shows how many passages were indexed, whether
   PII was masked, and whether suspicious passages were dropped.
2. **Ask a question.** Watch the Activity tab (right) as the agent works.
3. **Verify.** Click a numbered citation in the answer to open its source passage.
4. **Review.** Turn on "Review before release" to approve every answer. Long reports always pause.

### API

```bash
curl -F file=@report.pdf localhost:8000/ingest
curl -N -X POST localhost:8000/query -H 'Content-Type: application/json' \
     -d '{"question": "How did revenue change in 2025?"}'          # SSE stream
curl -N -X POST localhost:8000/query/<thread_id>/resume -H 'Content-Type: application/json' \
     -d '{"approved": true}'                                        # after an `interrupt` event
curl -X POST localhost:8000/query/naive -H 'Content-Type: application/json' \
     -d '{"question": "..."}'                                       # single-shot RAG baseline
curl localhost:8000/health/deps                                     # probes every dependency
```

SSE events: `thread`, `node` (agent progress), `cache_hit`, `interrupt` (approval needed),
`answer` (text + citations), `error` (a message that says what to do next).

`GET /health/deps` checks Postgres, Qdrant, Valkey, Ollama (including that the configured model is
pulled), SearXNG and Langfuse concurrently, and returns `ok` only if all are reachable.

## Performance

Everything runs on CPU by default. A question triggers about five LLM calls (route, rewrite, grade,
write, fact-check), so on a small machine an answer takes **minutes, not seconds**. That is expected
and not benchmarked here. To speed it up: use a GPU-enabled Ollama, a smaller model, or turn off
steps you don't need. Semantic-cache hits return instantly.

The first PDF is slower still because Docling downloads its layout and table models once. The
backend prefetches them at startup so this normally happens before you upload.

## Configuration

All settings are environment variables (see [backend/app/config.py](backend/app/config.py)).
The ones you are most likely to change:

| Variable | Default | Purpose |
|---|---|---|
| `OLLAMA_MODEL` | `qwen3:4b-instruct` | generator LLM. Use a **non-thinking** model: plain `qwen3:4b` writes ~350 tokens of reasoning before every answer (about 90 s per step on CPU) and ignores `think=false`. Needs Ollama 0.6.6+; the compose file pins 0.12.6 |
| `LANGFUSE_PORT` / `OLLAMA_PORT` | `3000` / `11434` | host ports, change if taken |
| `CACHE_THRESHOLD` | `0.92` | cosine similarity needed for a semantic cache hit |
| `LONG_REPORT_WORDS` | `250` | research answers at least this long require approval |
| `INJECTION_ML_ENABLED` | `true` | LLM Guard classifier on top of the regex scanner (~700 MB model) |
| `PII_ENTITIES` | structured IDs | add `PERSON,LOCATION` to mask names too |
| `CORS_ORIGINS` | `localhost:3002` | origins allowed to call the API from a browser |
| `MCP_SERVERS` | `{}` | JSON map of MCP servers the API can list tools from |
| `WARMUP_MODELS` | `true` | load models in the background at startup |

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| **WSL keeps rebooting; containers restart every few minutes** (Windows) | Check `%TEMP%\wsl-crashes\kernel-panic-*.txt`. If it shows `I/O error ... Read-error on swap-device` followed by `Kernel panic`, **the Windows drive is full**: WSL can't grow its virtual disks, so swap reads fail and the VM panics. Free space on `C:` (20 GB+), prune Docker inside WSL (`docker builder prune`, `docker image prune`), then reclaim it for Windows: `wsl --shutdown`, then in an admin PowerShell `Optimize-VHD -Path <path to ext4.vhdx> -Mode Full`. |
| **Site can't be reached** (`ERR_CONNECTION_REFUSED`) | The containers aren't running. On Windows the usual cause is WSL shutting down when idle (see [WSL notes](#windows--wsl2-notes)). Run `sh scripts/deploy.sh --no-build`. |
| Status pill: **"1 service down"** | Click it. It names the service and the fix. The most common one is `ollama`: the model isn't pulled, so run `docker compose exec ollama ollama pull qwen3:4b-instruct`. |
| Status pill: **"API offline"** | The API didn't answer two checks in a row. It may be busy with a long LLM run on a low-memory machine, so wait a minute. If it persists, `docker compose ps` and `docker compose logs backend`. |
| Answer fails with **"language model isn't available yet"** | Same as above: pull the model. |
| **"Can't reach the language model service"** | Ollama isn't running. `docker compose up -d ollama`. |
| Upload stays on **"Indexing"** | Normal for the first PDF (model download) or a large file on CPU. It times out after 15 minutes with a message. Uploading again is safe. |
| `address already in use` on start | Another service uses the port. Set `LANGFUSE_PORT` / `OLLAMA_PORT` in `.env`. |
| Everything is very slow, swap full | Out of memory. See [Requirements](#requirements). Close other containers or raise the WSL memory limit. |
| Langfuse shows "unhealthy" right after start | It runs database migrations on first start, which can take a minute or two. The compose healthchecks account for this. |
| `pull model manifest ... newer version of Ollama` | The Ollama image is too old for Qwen3. Use 0.6.6 or newer. |

## Windows / WSL2 notes

Run Docker inside WSL2. **WSL shuts its virtual machine down when it has no open session**, which
stops every container with it. Because the compose services use `restart: unless-stopped`, they
come back when WSL next starts, but the app is unreachable in between. To keep the stack up:

- keep a WSL terminal open, **or** run `wsl.exe -e sleep infinity` in the background, **or**
- set `vmIdleTimeout=-1` under `[wsl2]` in `%UserProfile%\.wslconfig`, then run `wsl --shutdown` once.

Also set `memory=` in `.wslconfig` to as much as you can spare (10 GB is a workable minimum for the
full stack).

**Keep disk headroom.** `ext4.vhdx` only grows, and it does not shrink when you delete files inside
WSL. Docker build cache and image layers pile up quickly (tens of GB), so prune periodically and
compact the disk image as described above. A nearly full Windows drive is the most common cause of
sudden WSL crashes.

## Development

```bash
uv sync                              # core + dev dependencies
uv run pytest                        # ~145 tests, fully offline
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

The design context (users, purpose, principles) lives in [PRODUCT.md](PRODUCT.md).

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
  app/            FastAPI app, config, dependency wiring, semantic cache, connectivity probes, routers
  ingestion/      parser (Docling/CSV), chunker, BGE-M3 embedder, CSV→Postgres loader, pipeline
  retrieval/      Qdrant hybrid store, RRF search, reranker
  agents/         LangGraph state, nodes/ (one function per node), prompts/, graph, checkpointer
  tools/          SQL analyst, SearXNG search, MCP client
  guardrails/     Presidio PII masking, injection scanners
  observability/  Langfuse setup, Prometheus metrics
evals/            golden set tooling, naive baseline, RAGAS runner, report
frontend/         Next.js app (rail, chat, inspector, status pill)
scripts/          deploy.sh
docker/           Dockerfile, Prometheus, Grafana (provisioned dashboard), SearXNG config
docs/             architecture, agent graph, decisions, results, images
tests/
```

## Known limitations

- Answers arrive as one event per run, not token-by-token; the Activity panel shows agent progress.
- CPU-only inference is slow, and the full stack is memory-hungry (see [Performance](#performance)).
- The semantic cache scans the 500 newest entries linearly. Fine for hundreds of entries, not millions.
- The SQL tool's safety is layered (validation, read-only transaction, timeout, row limit), but a
  dedicated read-only Postgres role limited to the `csv_data` schema would be the next hardening step.
- Small local models (4B) make weaker routers, critics and RAGAS judges than large ones; expect
  noisy evaluation scores and use a stronger `--judge-model` when you can.
- The BGE-M3 embedder is implemented directly on `transformers` rather than FlagEmbedding, because
  FlagEmbedding's loader conflicts with the `transformers` version pinned by LLM Guard.
- Models download on first use. Offline deployments need to pre-seed the `model_cache` volume.
