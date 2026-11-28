"""Evaluate naive vs agentic RAG with RAGAS and write docs/results.md.

    uv run python -m evals.run_ragas --limit 40

Requires the stack from docker-compose (Qdrant, Ollama, Postgres) with documents ingested and a
reviewed evals/golden_dataset.json (see evals/draft_golden.py).
"""

import argparse
import sys
from pathlib import Path

from langchain_core.embeddings import Embeddings

from evals.golden import load_golden
from evals.report import render_results_md
from evals.runners import run_agentic, run_naive
from evals.scoring import LABELS, aggregate, score_records


class EmbedderAdapter(Embeddings):
    """Expose our BGE-M3 embedder to RAGAS (answer relevancy needs embeddings)."""

    def __init__(self, embedder):
        self.embedder = embedder

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [dense for dense, _ in self.embedder.embed(texts)]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--golden", type=Path, default=Path("evals/golden_dataset.json"))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--judge-model", default=None, help="Ollama model for RAGAS (default: app LLM)")
    ap.add_argument("--out", type=Path, default=Path("docs/results.md"))
    ap.add_argument("--dataset-name", default="insightforge-golden")
    ap.add_argument("--no-langfuse", action="store_true")
    args = ap.parse_args(argv)

    items = load_golden(args.golden)[: args.limit]
    if not items:
        sys.exit("Golden dataset is empty. Run `python -m evals.draft_golden`, review it, and "
                 "copy approved items into evals/golden_dataset.json.")

    from langchain_ollama import ChatOllama
    from langgraph.checkpoint.memory import MemorySaver
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper

    from backend.agents.graph import build_graph
    from backend.app.config import get_settings
    from backend.app.deps import get_embedder, get_llm, get_retriever, make_agent_deps
    from backend.observability.langfuse_setup import configure_langfuse

    s = get_settings()
    judge_model = args.judge_model or s.ollama_model
    judge = LangchainLLMWrapper(
        ChatOllama(base_url=s.ollama_base_url, model=judge_model, temperature=0, reasoning=False)
    )
    embeddings = LangchainEmbeddingsWrapper(EmbedderAdapter(get_embedder()))

    print(f"Running naive baseline on {len(items)} questions...")
    naive_rec = run_naive(items, get_retriever(), get_llm(), s.rerank_top_k)
    print("Running agentic graph...")
    agentic_rec = run_agentic(items, build_graph(make_agent_deps(), MemorySaver()))

    print("Scoring with RAGAS...")
    naive_scores = score_records(items, naive_rec, judge, embeddings)
    agentic_scores = score_records(items, agentic_rec, judge, embeddings)

    md = render_results_md(
        aggregate(naive_scores), aggregate(agentic_scores), naive_rec, agentic_rec,
        meta={"Generator LLM": s.ollama_model, "Judge LLM": judge_model,
              "Embeddings": s.embedding_model, "Reranker": s.reranker_model},
    )
    args.out.write_text(md, encoding="utf-8")
    print(f"Wrote {args.out}")

    if not args.no_langfuse and configure_langfuse(s):
        from langfuse import get_client

        from evals.langfuse_push import ensure_dataset, push_run

        client = get_client()
        ensure_dataset(client, args.dataset_name, items)
        for system, rec, sc in (("naive", naive_rec, naive_scores),
                                ("agentic", agentic_rec, agentic_scores)):
            run = push_run(client, args.dataset_name, system, rec, sc, LABELS)
            print(f"Pushed Langfuse run {run}")
    elif not args.no_langfuse:
        print("Langfuse keys not set; skipped pushing scores.")


if __name__ == "__main__":
    main()
