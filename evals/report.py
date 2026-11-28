"""Render the naive-vs-agentic comparison to Markdown."""

import math
from datetime import date

from evals.runners import RunRecord
from evals.scoring import LABELS, METRICS, MetricSummary


def _fmt(v: float) -> str:
    return "n/a" if math.isnan(v) else f"{v:.3f}"


def _delta(a: float, n: float) -> str:
    if math.isnan(a) or math.isnan(n):
        return "n/a"
    d = a - n
    return f"{d:+.3f}"


def render_results_md(
    naive: dict[str, MetricSummary],
    agentic: dict[str, MetricSummary],
    naive_records: list[RunRecord],
    agentic_records: list[RunRecord],
    meta: dict[str, str],
) -> str:
    lines = [
        "# Evaluation results: naive RAG vs agentic RAG",
        "",
        f"Generated {date.today().isoformat()} by `python -m evals.run_ragas`.",
        "",
        "## Setup",
        *(f"- **{k}**: {v}" for k, v in meta.items()),
        f"- **Questions**: {len(naive_records)}",
        "",
        "## Scores (mean over questions, 0-1, higher is better)",
        "",
        "| Metric | Naive RAG | Agentic RAG | Delta |",
        "|---|---|---|---|",
    ]
    for m in METRICS:
        lines.append(
            f"| {LABELS[m]} | {_fmt(naive[m].mean)} | {_fmt(agentic[m].mean)} | "
            f"{_delta(agentic[m].mean, naive[m].mean)} |"
        )

    def stats(recs: list[RunRecord]) -> tuple[float, int]:
        lat = [r.latency_s for r in recs]
        return (sum(lat) / len(lat) if lat else math.nan, sum(1 for r in recs if not r.ok))

    nl, nf = stats(naive_records)
    al, af = stats(agentic_records)
    lines += [
        "",
        "## Cost and reliability",
        "",
        "| | Naive RAG | Agentic RAG |",
        "|---|---|---|",
        f"| Mean latency (s) | {_fmt(nl)} | {_fmt(al)} |",
        f"| Failed/empty answers | {nf} | {af} |",
        "",
        "## Notes",
        "- Scores are LLM-judged (RAGAS) and only as reliable as the judge model; small judges "
        "produce noisy scores and occasional unparseable outputs, which are excluded from the "
        "means (see valid counts below).",
        "- Delta = agentic minus naive. Differences under about 0.03 are within judge noise on "
        "a small dataset.",
        "",
        "### Valid score counts (questions the judge scored successfully)",
        "",
        "| Metric | Naive | Agentic |",
        "|---|---|---|",
        *(
            f"| {LABELS[m]} | {naive[m].n_valid}/{naive[m].n_total} | "
            f"{agentic[m].n_valid}/{agentic[m].n_total} |"
            for m in METRICS
        ),
        "",
    ]
    return "\n".join(lines)
